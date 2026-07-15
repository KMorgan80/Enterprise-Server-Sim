# main.py
"""
Simulation main loop.

Runs a streaming tick loop that fires every STREAM_TICK_SECONDS real seconds.
Each tick:
  1. sessions.tick()           — probabilistic logins/logouts (circadian-weighted)
  2. user_events.generate()    — in-session activity per active user (momentum-scaled)
  3. developer_events.generate()  — commits/deployments/config-changes per active dev
  4. login_events.generate()   — anomalous login injections (4 patterns)
  5. Every METRICS_TICK_INTERVAL ticks:
       server_metrics  — CPU/memory/disk/network per server (user-load + baselines)
       gateway_metrics — RPS/error/latency (CPU-coupled, cascade-aware)
       health_events   — status-transition events from metric thresholds
       disk drift      — monotonic disk baseline growth per active server
       incident mgmt   — open/close incidents from health transitions

Control (sim_control table, polled every 10 ticks):
  status      → pause (stopped) or resume (running) the tick loop
  speed       → hot-reload sim clock speed
  generation  → clear in-memory session/incident state (reset)
  anomaly rates → hot-reload from sim_control into ANOMALY_RATES

Scenarios (scenarios table, polled every 5 ticks):
  Active scenarios override ANOMALY_RATES for duration_ticks ticks, then
  auto-complete and restore rates from sim_control.

Disk baselines:
  Each server starts at a random 20–40 % baseline.  Every metrics tick the
  baseline drifts up by 0.005–0.015 % (log accumulation).  Developer chore
  events that mention purge/rotate/compress reset the targeted server's baseline.

Incidents:
  Opened automatically when a server transitions to "critical" (or "warning"
  if no critical incident is already open).  Closed when the server recovers
  or when a developer deploys to the affected server.
"""
import logging
import random
import time

from config import (
    ANOMALY_RATES,
    STREAM_TICK_SECONDS, METRICS_TICK_INTERVAL,
    SIM_TIME_SPEED, SIM_TIME_OFFSET_HOURS, SIM_TIME_DAY_OFFSET,
)
from db.connection import get_connection, execute_many, execute_query
from utils import sim_clock
from generators import (
    sessions, user_events, login_events,
    developer_events, server_metrics, gateway_metrics, health_events,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ─── Insert Queries ───────────────────────────────────────────────────────────

_INSERT_LOGIN_EVENTS = """
    INSERT INTO login_events
        (time, user_id, ip_address, region, city, success, failure_reason)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
"""
_INSERT_USER_EVENTS = """
    INSERT INTO user_events
        (time, user_id, session_id, event_type, resource)
    VALUES (%s, %s, %s, %s, %s)
"""
_INSERT_DEV_EVENTS = """
    INSERT INTO developer_events
        (time, developer_id, event_type, target_service, description)
    VALUES (%s, %s, %s, %s, %s)
"""
_INSERT_SERVER_METRICS = """
    INSERT INTO server_metrics
        (time, server_id, cpu_percent, memory_percent, disk_percent, network_io_mbps, is_degraded)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
"""
_INSERT_GATEWAY_METRICS = """
    INSERT INTO gateway_metrics
        (time, server_id, requests_per_sec, error_rate, latency_ms)
    VALUES (%s, %s, %s, %s, %s)
"""
_INSERT_HEALTH_EVENTS = """
    INSERT INTO service_health_events
        (time, server_id, status, triggered_by)
    VALUES (%s, %s, %s, %s)
"""

# ─── Keyword sets ─────────────────────────────────────────────────────────────

# Developer event descriptions containing these keywords trigger a disk baseline
# reset for the targeted server in main.py.
_DISK_CLEANUP_KEYWORDS = frozenset({"purge", "rotate", "compress"})

# Anomaly rate keys that can be overridden by sim_control or scenarios.
_RATE_KEYS = frozenset(ANOMALY_RATES.keys())


# ─── Entity Loader ────────────────────────────────────────────────────────────

def load_entity_pools(conn) -> dict:
    """
    Load static entity pools from the DB.

    Called once at startup and again on generation change (reset).  The returned
    dicts are read-only during the tick loop — no generator mutates them.
    """
    with conn.cursor() as cur:
        cur.execute("SELECT id, name, service_type, environment, is_active FROM servers")
        servers = [
            {"id": r[0], "name": r[1], "service_type": r[2], "environment": r[3], "is_active": r[4]}
            for r in cur.fetchall()
        ]

        cur.execute("SELECT id, username, department, is_active FROM users")
        users = [
            {"id": r[0], "username": r[1], "department": r[2], "is_active": r[3]}
            for r in cur.fetchall()
        ]

        cur.execute("SELECT id, name, username, team FROM developers")
        developers = [
            {"id": r[0], "name": r[1], "username": r[2], "team": r[3]}
            for r in cur.fetchall()
        ]

        cur.execute("SELECT user_id, ip_address, region, city FROM user_known_locations")
        user_locations: dict = {}
        for user_id, ip, region, city in cur.fetchall():
            user_locations.setdefault(user_id, []).append(
                {"ip_address": ip, "region": region, "city": city}
            )

    logger.info(
        f"Loaded — {len(servers)} servers, {len(users)} users, "
        f"{len(developers)} developers, "
        f"{sum(len(v) for v in user_locations.values())} known locations"
    )
    return {
        "servers":        servers,
        "users":          users,
        "developers":     developers,
        "user_locations": user_locations,
    }


# ─── Control Helpers ──────────────────────────────────────────────────────────

def _read_control(conn) -> dict:
    """Read all sim_control rows into a plain {key: value} dict."""
    with conn.cursor() as cur:
        cur.execute("SELECT key, value FROM sim_control")
        return {row[0]: row[1] for row in cur.fetchall()}


def _apply_rates_from_control(ctrl: dict) -> None:
    """
    Write sim_control anomaly-rate values into the in-memory ANOMALY_RATES dict.
    Called after control poll and after scenario completion to restore baseline rates.
    """
    for key in _RATE_KEYS:
        if key in ctrl:
            ANOMALY_RATES[key] = float(ctrl[key])


# ─── Incident Helpers ─────────────────────────────────────────────────────────

def _open_incident(conn, open_incidents: dict, server_id: int, severity: str,
                   triggered_by: str | None, now) -> None:
    """Open a new incident for server_id if one is not already open."""
    if server_id in open_incidents:
        return
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO incidents (opened_at, server_id, severity, triggered_by, status)
            VALUES (%s, %s, %s, %s, 'open')
            RETURNING id
        """, (now, server_id, severity, triggered_by))
        row = cur.fetchone()
        conn.commit()
    if row:
        open_incidents[server_id] = row[0]
        logger.info(f"Incident #{row[0]} opened — server {server_id} is {severity} ({triggered_by})")


def _close_incident(conn, open_incidents: dict, server_id: int, now) -> None:
    """Resolve the open incident for server_id, if any."""
    incident_id = open_incidents.pop(server_id, None)
    if incident_id is None:
        return
    with conn.cursor() as cur:
        cur.execute("""
            UPDATE incidents SET status = 'resolved', resolved_at = %s WHERE id = %s
        """, (now, incident_id))
        conn.commit()
    logger.info(f"Incident #{incident_id} resolved — server {server_id} recovered.")


def _manage_incidents(conn, he_rows: list, open_incidents: dict, now) -> None:
    """
    Open / close incidents based on the health-event batch from this metrics tick.

    Rules:
      critical status  → open a critical incident (if not already open)
      warning  status  → open a warning incident  (if no incident of any kind open)
      recovered/healthy → close any open incident
    """
    for (t, server_id, status, triggered_by) in he_rows:
        if status == "critical":
            _open_incident(conn, open_incidents, server_id, "critical", triggered_by, t)
        elif status == "warning":
            _open_incident(conn, open_incidents, server_id, "warning",  triggered_by, t)
        elif status in ("recovered", "healthy"):
            _close_incident(conn, open_incidents, server_id, t)


# ─── Scenario Helpers ─────────────────────────────────────────────────────────

def _manage_scenario(conn, ctrl: dict) -> None:
    """
    Poll for an active scenario, apply its rate overrides to ANOMALY_RATES,
    and decrement its tick counter.  When ticks_remaining reaches 0 the scenario
    is marked 'completed' and rates are restored from sim_control.
    """
    with conn.cursor() as cur:
        cur.execute("""
            SELECT id, name, config_overrides, ticks_remaining
            FROM scenarios
            WHERE status = 'active'
            LIMIT 1
        """)
        row = cur.fetchone()

    if not row:
        return

    scenario_id, name, overrides, remaining = row

    # Apply scenario overrides to ANOMALY_RATES (overrides is a dict from JSONB).
    for key, val in overrides.items():
        if key in _RATE_KEYS:
            ANOMALY_RATES[key] = float(val)

    if remaining is not None and remaining <= 0:
        # Scenario has run its full duration — mark complete and restore rates.
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE scenarios SET status = 'completed', ticks_remaining = 0
                WHERE id = %s
            """, (scenario_id,))
            conn.commit()
        _apply_rates_from_control(ctrl)
        logger.info(f"Scenario '{name}' completed — anomaly rates restored.")
    elif remaining is not None:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE scenarios SET ticks_remaining = ticks_remaining - 1
                WHERE id = %s
            """, (scenario_id,))
            conn.commit()


# ─── Entry Point ──────────────────────────────────────────────────────────────

def main() -> None:
    sim_clock.init()
    conn  = get_connection()
    pools = load_entity_pools(conn)

    # Build lookup structures from the static pools.
    user_map         = {u["id"]: u for u in pools["users"]}
    server_name_to_id = {s["name"]: s["id"] for s in pools["servers"]}

    # Disk baselines: each server starts between 20–40 % full to model different
    # fill states (some servers have been running longer).
    disk_baselines: dict[int, float] = {
        s["id"]: random.uniform(20.0, 40.0)
        for s in pools["servers"] if s["is_active"]
    }

    # In-memory state dicts — keyed by entity id.
    active_user_sessions: dict = {}
    active_dev_sessions:  dict = {}
    server_states:        dict = {}  # server_id → last emitted health status
    open_incidents:       dict = {}  # server_id → incident_id

    tick_count       = 0
    ctrl_status      = "running"
    ctrl_generation  = 1
    ctrl_speed       = SIM_TIME_SPEED
    ctrl_day_offset  = SIM_TIME_DAY_OFFSET
    ctrl             = {}   # latest sim_control snapshot

    logger.info(
        f"Simulation running — tick every {STREAM_TICK_SECONDS}s "
        f"| speed={SIM_TIME_SPEED}x | offset={SIM_TIME_OFFSET_HOURS:+}h "
        f"| day_offset={SIM_TIME_DAY_OFFSET:+d}d"
    )

    try:
        while True:
            tick_count += 1

            # ── Poll sim_control every 10 ticks (~20 real seconds) ─────────────
            if tick_count % 10 == 0:
                try:
                    ctrl       = _read_control(conn)
                    new_gen        = int(ctrl.get("generation",  1))
                    new_speed      = float(ctrl.get("speed",      SIM_TIME_SPEED))
                    new_day_offset = int(ctrl.get("day_offset",   0))
                    new_status     = ctrl.get("status", "running")

                    if new_gen != ctrl_generation:
                        # API triggered a reset — clear all in-memory state.
                        ctrl_generation = new_gen
                        active_user_sessions.clear()
                        active_dev_sessions.clear()
                        server_states.clear()
                        open_incidents.clear()
                        # Re-initialise disk baselines for the new generation.
                        disk_baselines = {
                            s["id"]: random.uniform(20.0, 40.0)
                            for s in pools["servers"] if s["is_active"]
                        }
                        logger.info(f"Generation → {new_gen}: all in-memory state reset.")

                    if new_speed != ctrl_speed:
                        sim_clock.update(speed=new_speed)
                        ctrl_speed = new_speed
                        logger.info(f"Sim speed → {new_speed}x")

                    if new_day_offset != ctrl_day_offset:
                        delta = new_day_offset - ctrl_day_offset
                        sim_clock.update(day_delta=delta)
                        ctrl_day_offset = new_day_offset
                        logger.info(f"Sim day shifted {delta:+d}d → day_offset={new_day_offset:+d}d")

                    ctrl_status = new_status

                    # Hot-reload anomaly rates from sim_control (unless a
                    # scenario is currently overriding them).
                    with conn.cursor() as cur:
                        cur.execute("SELECT 1 FROM scenarios WHERE status = 'active' LIMIT 1")
                        scenario_active = cur.fetchone() is not None
                    if not scenario_active:
                        _apply_rates_from_control(ctrl)

                except Exception as e:
                    logger.warning(f"Control poll failed: {e}")

            # ── Pause when stopped ─────────────────────────────────────────────
            if ctrl_status == "stopped":
                time.sleep(STREAM_TICK_SECONDS / sim_clock.get_speed())
                continue

            # ── Scenario management every 5 ticks ─────────────────────────────
            if tick_count % 5 == 0:
                try:
                    _manage_scenario(conn, ctrl)
                except Exception as e:
                    logger.warning(f"Scenario management failed: {e}")

            now = sim_clock.now()

            # ── Session management ─────────────────────────────────────────────
            active_user_sessions, active_dev_sessions, session_login_rows = sessions.tick(
                active_user_sessions, active_dev_sessions,
                pools["users"], pools["developers"], pools["user_locations"],
                conn, now,
            )

            # ── Per-tick event generators ──────────────────────────────────────
            # user_events.generate() mutates active_user_sessions in-place to
            # update last_event_at for momentum tracking.
            ue_rows = user_events.generate(active_user_sessions, user_map, now)
            de_rows = developer_events.generate(
                active_dev_sessions, pools["developers"], pools["servers"], now
            )
            anomaly_rows = login_events.generate(pools["users"], pools["user_locations"], now)

            # ── Process developer events for side-effects ──────────────────────
            # Disk cleanup: reset baseline for servers mentioned in cleanup chores.
            # Deployment: resolve any open incident for the targeted server.
            for (t, dev_id, event_type, target, desc) in de_rows:
                desc_lower = desc.lower()
                if any(kw in desc_lower for kw in _DISK_CLEANUP_KEYWORDS):
                    sid = server_name_to_id.get(target)
                    if sid is not None:
                        disk_baselines[sid] = random.uniform(15.0, 30.0)
                        logger.debug(f"Disk baseline reset for {target}: {desc[:60]}")
                if event_type == "deployment":
                    sid = server_name_to_id.get(target)
                    if sid is not None and sid in open_incidents:
                        _close_incident(conn, open_incidents, sid, t)

            # ── Server / gateway metrics every METRICS_TICK_INTERVAL ticks ─────
            sm_rows, gm_rows, he_rows = [], [], []
            if tick_count % METRICS_TICK_INTERVAL == 0:
                # Build state maps for the generators before calling them.
                server_name_states = {
                    s["name"]: server_states.get(s["id"], "healthy")
                    for s in pools["servers"]
                }

                sm_rows = server_metrics.generate(
                    pools["servers"], now,
                    active_user_count=len(active_user_sessions),
                    disk_baselines=disk_baselines,
                )

                # cpu_map: server_id → cpu_percent from this tick's readings.
                cpu_map = {row[1]: float(row[2]) for row in sm_rows}

                gm_rows = gateway_metrics.generate(
                    pools["servers"], now,
                    cpu_map=cpu_map,
                    server_name_states=server_name_states,
                )

                he_rows, server_states = health_events.generate(sm_rows, server_states)

                # Drift disk baselines upward (monotonic log accumulation).
                for server in pools["servers"]:
                    if server["is_active"]:
                        sid = server["id"]
                        disk_baselines[sid] = min(
                            95.0,
                            disk_baselines.get(sid, 25.0) + random.uniform(0.005, 0.015)
                        )

                # Open / close incidents based on health transitions.
                try:
                    _manage_incidents(conn, he_rows, open_incidents, now)
                except Exception as e:
                    logger.warning(f"Incident management failed: {e}")

            # ── Bulk writes ────────────────────────────────────────────────────
            all_login_rows = session_login_rows + anomaly_rows
            if all_login_rows: execute_many(conn, _INSERT_LOGIN_EVENTS,    all_login_rows)
            if ue_rows:        execute_many(conn, _INSERT_USER_EVENTS,     ue_rows)
            if de_rows:        execute_many(conn, _INSERT_DEV_EVENTS,      de_rows)
            if sm_rows:        execute_many(conn, _INSERT_SERVER_METRICS,  sm_rows)
            if gm_rows:        execute_many(conn, _INSERT_GATEWAY_METRICS, gm_rows)
            if he_rows:        execute_many(conn, _INSERT_HEALTH_EVENTS,   he_rows)

            # ── Progress log every 10 ticks ────────────────────────────────────
            if tick_count % 10 == 0:
                logger.info(
                    f"Tick {tick_count:>5} | sim {now.strftime('%m-%d %H:%M')} | "
                    f"users {len(active_user_sessions)}/{len(pools['users'])} active | "
                    f"devs {len(active_dev_sessions)}/{len(pools['developers'])} active | "
                    f"incidents {len(open_incidents)} open"
                )

            time.sleep(STREAM_TICK_SECONDS / sim_clock.get_speed())

    except KeyboardInterrupt:
        logger.info("Simulation stopped.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
