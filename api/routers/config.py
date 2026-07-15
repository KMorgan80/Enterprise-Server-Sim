# api/routers/config.py
"""
Endpoints for reading and writing simulator runtime configuration, and for
managing simulation scenarios.

All mutable settings live in the sim_control table so changes survive container
restarts and are visible to the simulator without any shared memory.

The simulator polls this table every 10 ticks (~20 seconds) and applies:
  status      → pause / resume the tick loop
  speed       → hot-reload sim clock speed via sim_clock.update()
  generation  → clear in-memory session state (reset)

Anomaly rates are picked up within 10 ticks because main.py reads them from
sim_control on each control poll (unless a scenario is active).

Scenarios:
  GET  /api/config/scenarios                 — list all scenarios with status
  POST /api/config/scenarios/{id}/activate   — activate a scenario
  POST /api/config/scenarios/{id}/deactivate — cancel active scenario
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from database import Db

router = APIRouter(prefix="/api/config", tags=["config"])

# Keys the API is permitted to overwrite directly.  'status' and 'generation'
# are managed exclusively through the /control/{action} endpoint.
_WRITABLE_KEYS = {
    # Clock
    "speed",
    "offset_hours",
    "day_offset",
    # Anomaly injection rates
    "suspicious_login_chance",
    "brute_force_chance",
    "high_utilization_chance",
    "exfil_chance",
    "privilege_escalation_chance",
    "lateral_movement_chance",
    "slow_brute_force_chance",
    "credential_stuffing_chance",
    # Detection thresholds / windows
    "inactivity_threshold_hours",
    "brute_force_window_minutes",
    "off_hours_start_utc",
    "off_hours_end_utc",
}


@router.get("")
def get_config():
    """Return all sim_control rows as {key: {value, updated_at}}."""
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT key, value, updated_at FROM sim_control ORDER BY key")
            rows = cur.fetchall()
    return {r[0]: {"value": r[1], "updated_at": r[2].isoformat()} for r in rows}


class ConfigUpdate(BaseModel):
    updates: dict[str, str]


@router.put("")
def update_config(body: ConfigUpdate):
    """
    Overwrite one or more writable sim_control keys.

    Rejects any key not in _WRITABLE_KEYS with a 400 so callers cannot
    accidentally clobber status or generation.
    """
    bad = set(body.updates) - _WRITABLE_KEYS
    if bad:
        raise HTTPException(status_code=400, detail=f"Read-only or unknown keys: {sorted(bad)}")

    with Db() as conn:
        with conn.cursor() as cur:
            for key, value in body.updates.items():
                # Upsert so that keys added after initial schema creation
                # (e.g. day_offset on an existing volume) are created on first write.
                cur.execute("""
                    INSERT INTO sim_control (key, value, updated_at)
                    VALUES (%s, %s, NOW())
                    ON CONFLICT (key) DO UPDATE
                        SET value = EXCLUDED.value, updated_at = NOW()
                """, (key, value))
        conn.commit()
    return {"updated": sorted(body.updates.keys())}


@router.post("/control/{action}")
def sim_control_action(action: str):
    """
    Simulator lifecycle actions:
      start  – set status = 'running'  (resumes the tick loop)
      stop   – set status = 'stopped'  (pauses the tick loop)
      reset  – increment generation    (main.py clears in-memory sessions) AND
               close all open DB sessions so the active-session count resets
               to zero immediately rather than drifting until natural logouts.
    """
    if action not in ("start", "stop", "reset"):
        raise HTTPException(status_code=400, detail="Action must be start, stop, or reset")

    with Db() as conn:
        with conn.cursor() as cur:
            if action == "start":
                cur.execute(
                    "UPDATE sim_control SET value = 'running', updated_at = NOW() WHERE key = 'status'"
                )

            elif action == "stop":
                cur.execute(
                    "UPDATE sim_control SET value = 'stopped', updated_at = NOW() WHERE key = 'status'"
                )

            elif action == "reset":
                # Increment generation — main.py detects the change and clears
                # its in-memory state dicts on the next control poll.
                cur.execute("""
                    UPDATE sim_control
                    SET value = (value::integer + 1)::text, updated_at = NOW()
                    WHERE key = 'generation'
                """)
                # Close all open DB sessions so the API's active-session count
                # drops to zero immediately.
                cur.execute(
                    "UPDATE user_sessions SET logout_time = NOW() WHERE logout_time IS NULL"
                )
                cur.execute(
                    "UPDATE developer_sessions SET logout_time = NOW() WHERE logout_time IS NULL"
                )
                # Cancel any active scenario so rates reset cleanly.
                cur.execute("""
                    UPDATE scenarios SET status = 'inactive', ticks_remaining = duration_ticks
                    WHERE status = 'active'
                """)
                # Resume the simulator automatically after a reset.
                cur.execute(
                    "UPDATE sim_control SET value = 'running', updated_at = NOW() WHERE key = 'status'"
                )
        conn.commit()

    return {"action": action, "ok": True}


# ─── Scenario Endpoints ───────────────────────────────────────────────────────

@router.get("/scenarios")
def get_scenarios():
    """Return all predefined simulation scenarios with current status."""
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, name, display_name, description, status,
                       started_at, ticks_remaining, duration_ticks, config_overrides
                FROM scenarios
                ORDER BY name
            """)
            rows = cur.fetchall()

    return [
        {
            "id":               r[0],
            "name":             r[1],
            "display_name":     r[2],
            "description":      r[3],
            "status":           r[4],
            "started_at":       r[5].isoformat() if r[5] else None,
            "ticks_remaining":  r[6],
            "duration_ticks":   r[7],
            "config_overrides": r[8],
        }
        for r in rows
    ]


@router.post("/scenarios/{scenario_id}/activate")
def activate_scenario(scenario_id: int):
    """
    Activate a scenario.  Any currently active scenario is deactivated first
    (completed → inactive) so only one scenario runs at a time.

    The simulator detects the status change within 5 ticks and starts applying
    the scenario's config_overrides to ANOMALY_RATES.
    """
    with Db() as conn:
        with conn.cursor() as cur:
            # Deactivate any currently active scenario.
            cur.execute("""
                UPDATE scenarios SET status = 'inactive', ticks_remaining = duration_ticks
                WHERE status = 'active'
            """)

            # Activate the requested scenario.
            cur.execute("""
                UPDATE scenarios
                SET status          = 'active',
                    started_at      = NOW(),
                    ticks_remaining = duration_ticks
                WHERE id = %s
                RETURNING id, name, duration_ticks
            """, (scenario_id,))
            row = cur.fetchone()
            if not row:
                conn.rollback()
                raise HTTPException(status_code=404, detail="Scenario not found")
        conn.commit()

    return {
        "id":             row[0],
        "name":           row[1],
        "duration_ticks": row[2],
        "status":         "active",
    }


@router.post("/scenarios/{scenario_id}/deactivate")
def deactivate_scenario(scenario_id: int):
    """
    Cancel an active scenario early.  Rates will be restored from sim_control
    on the simulator's next control poll (~10 ticks, ~20 real seconds).
    """
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE scenarios
                SET status = 'inactive', ticks_remaining = duration_ticks
                WHERE id = %s AND status = 'active'
                RETURNING id, name
            """, (scenario_id,))
            row = cur.fetchone()
            if not row:
                conn.rollback()
                raise HTTPException(status_code=404, detail="Scenario not active or not found")
        conn.commit()

    return {"id": row[0], "name": row[1], "status": "inactive"}
