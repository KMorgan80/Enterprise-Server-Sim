# analytics/detectors/off_hours.py
"""
Detects successful logins that occur outside normal business hours.

"Off-hours" boundaries default to before 07:00 or after 21:00 UTC but are
tunable live via sim_control keys off_hours_end_utc / off_hours_start_utc,
so the Config page can widen or narrow the alert window without a restart.

Uses a 24-hour sim-time lookback because the simulation backdates off-hours
events to early-morning hours, so they are always several sim-hours in the
past by the time the engine runs.
"""
from datetime import timedelta

_QUERY = """
    SELECT user_id, ip_address, region, city,
           TO_CHAR(time AT TIME ZONE 'UTC', 'HH24:MI') AS login_time
    FROM login_events
    WHERE time    > %s
      AND success = TRUE
      AND (
          EXTRACT(HOUR FROM time AT TIME ZONE 'UTC') <  %s
          OR
          EXTRACT(HOUR FROM time AT TIME ZONE 'UTC') >= %s
      )
"""


def detect(conn, sim_now, cfg) -> list:
    """
    Returns one finding per off-hours login event in the last 24 sim-hours.
    The engine's 1-hour dedup window prevents the same login from being
    re-flagged on every analytics pass.

    off_hours_end_utc   — hour at which "normal hours" begin (default 7)
    off_hours_start_utc — hour at which "normal hours" end   (default 21)
    """
    cutoff      = sim_now - timedelta(hours=24)
    off_end     = int(cfg.get("off_hours_end_utc",   7))
    off_start   = int(cfg.get("off_hours_start_utc", 21))

    with conn.cursor() as cur:
        cur.execute(_QUERY, (cutoff, off_end, off_start))
        rows = cur.fetchall()

    findings = []
    for user_id, ip_address, region, city, login_time in rows:
        location = f"{city}, {region}" if city and region else ip_address
        findings.append({
            "finding_type": "off_hours_login",
            "severity":     "low",
            "entity_type":  "user",
            "entity_id":    user_id,
            "description":  (
                f"Login outside normal business hours at {login_time} UTC "
                f"from {location}. "
                f"Off-hours window: before {off_end:02d}:00 or after {off_start:02d}:00 UTC."
            ),
        })

    return findings
