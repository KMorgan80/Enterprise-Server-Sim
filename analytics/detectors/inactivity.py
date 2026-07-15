# analytics/detectors/inactivity.py
"""
Detects logins from previously dormant accounts.

A sudden login after a long absence can indicate credential compromise or
account takeover — an attacker who obtained credentials but waited before
using them.

The inactivity threshold is read live from cfg (populated from sim_control)
on each detection pass so changes made via the Config page take effect
immediately without restarting the container.
"""
from datetime import timedelta
from config import INACTIVITY_THRESHOLD_HOURS  # startup fallback only

_QUERY = """
    WITH login_history AS (
        SELECT
            user_id,
            time,
            LAG(time) OVER (PARTITION BY user_id ORDER BY time) AS prev_login
        FROM login_events
        WHERE success = TRUE
          AND time    > %s
    )
    SELECT user_id, time, prev_login
    FROM login_history
    WHERE time > %s
      AND (prev_login IS NULL OR time - prev_login > %s)
"""


def detect(conn, sim_now, cfg) -> list:
    """
    Flags users whose most recent successful login follows a gap longer than
    the configured inactivity threshold (read from cfg at call time).
    """
    threshold_hours = float(cfg.get("inactivity_threshold_hours", INACTIVITY_THRESHOLD_HOURS))
    threshold_td    = timedelta(hours=threshold_hours)

    history_cutoff    = sim_now - timedelta(days=30)
    detection_cutoff  = sim_now - timedelta(hours=24)

    with conn.cursor() as cur:
        cur.execute(_QUERY, (history_cutoff, detection_cutoff, threshold_td))
        rows = cur.fetchall()

    findings = []
    for user_id, login_time, prev_login in rows:
        if prev_login is None:
            gap_desc = "no prior login on record"
        else:
            hours = (login_time - prev_login).total_seconds() / 3600
            if hours >= 48:
                gap_desc = f"last login was {int(hours // 24)} days ago"
            else:
                gap_desc = f"last login was {int(hours)} hours ago"

        findings.append({
            "finding_type": "inactivity_login",
            "severity":     "medium",
            "entity_type":  "user",
            "entity_id":    user_id,
            "description":  (
                f"Login from a previously dormant account — {gap_desc}. "
                f"Possible credential compromise or account takeover."
            ),
        })

    return findings
