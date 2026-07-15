# analytics/engine.py
"""
Background analytics engine that runs all anomaly detectors on a fixed cadence.

Runs in a daemon thread (started by entrypoint.py) with its own DB connection —
psycopg2 connections are not thread-safe so it cannot share the simulator's
connection.

Each detection pass:
  1. Reads the current sim time from sim_clock.now() — all time windows in
     detector queries are anchored to sim time, not PostgreSQL NOW(), so that
     detectors work correctly regardless of offset_hours / day_offset / speed.
  2. Reads live detector config (window durations, thresholds) from sim_control.
  3. Runs each detector and collects findings.
  4. Deduplicates: a new finding is suppressed only if an existing unresolved
     finding of EQUAL OR HIGHER severity already exists within the 1-hour sim-time
     dedup window.  Lower-severity existing findings do NOT suppress escalations.
  5. Persists new findings with detected_at = sim_now so the heatmap and user
     detail views reflect the simulated time-of-day / day-of-week correctly.
  6. Logs per-detector wall-clock timing; emits a WARNING for any detector that
     takes more than 500 ms.

Daily maintenance calls cleanup_old_data() to prune aged-out rows.
"""
import logging
import time as _time
from datetime import datetime, timezone, timedelta

from db.connection import execute_query
from utils import sim_clock
from analytics.detectors import (
    brute_force,
    suspicious_login,
    off_hours,
    high_utilization,
    inactivity,
    lateral_movement,
    data_exfiltration,
    privilege_escalation,
    slow_brute_force,
    impossible_travel,
    correlated_attack,
    credential_stuffing,
)

logger = logging.getLogger(__name__)

ANALYTICS_INTERVAL = 30   # real seconds between detection passes
_DEDUP_WINDOW_HOURS = 1   # sim-time window for duplicate suppression
_CLEANUP_INTERVAL   = 86_400  # real seconds between cleanup_old_data() calls (~24 h)

_DETECTORS = [
    brute_force,
    suspicious_login,
    off_hours,
    high_utilization,
    inactivity,
    lateral_movement,
    data_exfiltration,
    privilege_escalation,
    slow_brute_force,
    impossible_travel,
    correlated_attack,
    credential_stuffing,
]

# Findings are stored with detected_at = sim_now so timestamps match the
# simulated time rather than the real wall clock.
_INSERT_FINDING = """
    INSERT INTO anomaly_findings
        (detected_at, finding_type, severity, entity_type, entity_id, description)
    VALUES (%s, %s, %s, %s, %s, %s)
"""

# Suppress a new finding only when an existing unresolved finding of the SAME
# OR HIGHER severity already exists within the dedup window.
# Using a CASE expression means a medium existing finding will NOT suppress an
# incoming critical — the escalation will be recorded as a new row.
_DEDUP_CHECK = """
    SELECT 1 FROM anomaly_findings
    WHERE finding_type = %s
      AND entity_type  = %s
      AND entity_id    IS NOT DISTINCT FROM %s
      AND resolved     = FALSE
      AND detected_at  > %s
      AND CASE severity
              WHEN 'critical' THEN 4
              WHEN 'high'     THEN 3
              WHEN 'medium'   THEN 2
              WHEN 'low'      THEN 1
              ELSE 0
          END >= %s
    LIMIT 1
"""

_SEV_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}

# sim_control keys that detectors can read at runtime to tune their behaviour.
_DETECTOR_CONFIG_KEYS = [
    "brute_force_window_minutes",
    "off_hours_start_utc",
    "off_hours_end_utc",
    "inactivity_threshold_hours",
]

_CLEANUP_CALL = "SELECT cleanup_old_data()"


# ─── Public entry point ───────────────────────────────────────────────────────

def run(conn) -> None:
    """
    Main analytics loop.  Runs forever; call in a daemon thread.

    Errors in a single detection pass are logged and swallowed so a bad
    detector query never kills the loop.  The daily cleanup call is similarly
    guarded.
    """
    logger.info("Analytics engine started.")
    last_cleanup = _time.monotonic()

    while True:
        try:
            _run_pass(conn)
        except Exception as e:
            logger.error(f"Analytics pass failed: {e}")

        # Daily maintenance: prune old resolved findings and closed sessions.
        if _time.monotonic() - last_cleanup >= _CLEANUP_INTERVAL:
            try:
                execute_query(conn, _CLEANUP_CALL, ())
                conn.commit()
                logger.info("Daily cleanup_old_data() completed.")
                last_cleanup = _time.monotonic()
            except Exception as e:
                logger.error(f"Daily cleanup failed: {e}")

        _time.sleep(ANALYTICS_INTERVAL)


# ─── Internal helpers ─────────────────────────────────────────────────────────

def _read_detector_config(conn) -> dict:
    """
    Read live-tunable detector config from sim_control.
    Returns a plain {key: value_string} dict; detectors cast values as needed.
    Missing keys fall back to detector defaults.
    """
    with conn.cursor() as cur:
        cur.execute(
            "SELECT key, value FROM sim_control WHERE key = ANY(%s)",
            (_DETECTOR_CONFIG_KEYS,)
        )
        return {row[0]: row[1] for row in cur.fetchall()}


def _run_pass(conn) -> None:
    """
    Run every detector once, deduplicate, and persist new findings.

    All time windows are anchored to the current simulated time so the engine
    works correctly regardless of offset_hours / day_offset configuration.
    """
    sim_now     = sim_clock.now()
    dedup_since = sim_now - timedelta(hours=_DEDUP_WINDOW_HOURS)
    cfg         = _read_detector_config(conn)

    total      = 0
    pass_start = _time.perf_counter()

    for detector in _DETECTORS:
        det_start = _time.perf_counter()
        try:
            findings = detector.detect(conn, sim_now, cfg)
        except Exception as e:
            logger.error(f"{detector.__name__} failed: {e}")
            continue
        elapsed_ms = (_time.perf_counter() - det_start) * 1000

        if elapsed_ms > 500:
            logger.warning(
                f"{detector.__name__} slow: {elapsed_ms:.0f} ms — "
                f"consider adding an index or tightening the query window."
            )
        else:
            logger.debug(
                f"{detector.__name__}: {len(findings)} finding(s) in {elapsed_ms:.0f} ms"
            )

        for f in findings:
            if _already_flagged(conn, f, dedup_since):
                continue
            execute_query(conn, _INSERT_FINDING, (
                sim_now,
                f["finding_type"],
                f["severity"],
                f["entity_type"],
                f["entity_id"],
                f["description"],
            ))
            logger.warning(
                f"[{f['severity'].upper()}] {f['finding_type']} — "
                f"{f['entity_type']} {f['entity_id']}: {f['description'][:80]}"
            )
            total += 1

    pass_ms = (_time.perf_counter() - pass_start) * 1000
    if total:
        logger.info(
            f"Analytics pass complete — {total} new finding(s) in {pass_ms:.0f} ms total."
        )
    else:
        logger.debug(f"Analytics pass complete — nothing new ({pass_ms:.0f} ms).")


def _already_flagged(conn, finding: dict, dedup_since) -> bool:
    """
    Return True if a matching unresolved finding of EQUAL OR HIGHER severity
    already exists within the sim-time dedup window.

    A lower-severity existing finding does NOT suppress a higher-severity
    incoming one, so severity escalations are always recorded.
    """
    with conn.cursor() as cur:
        cur.execute(_DEDUP_CHECK, (
            finding["finding_type"],
            finding["entity_type"],
            finding["entity_id"],         # may be None for network findings
            dedup_since,
            _SEV_RANK.get(finding["severity"], 1),
        ))
        return cur.fetchone() is not None
