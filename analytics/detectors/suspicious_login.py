# analytics/detectors/suspicious_login.py
"""
Detects successful logins from unrecognised IP addresses.

Joins login_events against user_known_locations.  Any successful login whose
source IP has no matching entry in that table is flagged as suspicious —
it means the user authenticated from a location they have never used before.
"""
from datetime import timedelta

_QUERY = """
    SELECT le.user_id, le.ip_address, le.region, le.city
    FROM login_events le
    LEFT JOIN user_known_locations ukl
        ON ukl.user_id = le.user_id AND ukl.ip_address = le.ip_address
    WHERE le.time   > %s
      AND le.success = TRUE
      AND ukl.id    IS NULL
"""


def detect(conn, sim_now, cfg) -> list:
    """
    Returns one finding per suspicious login event observed in the last
    10 sim-minutes.  The 10-minute window is shorter than the engine's 1-hour
    dedup window so each distinct incident is caught exactly once.
    """
    cutoff = sim_now - timedelta(minutes=10)

    with conn.cursor() as cur:
        cur.execute(_QUERY, (cutoff,))
        rows = cur.fetchall()

    findings = []
    for user_id, ip_address, region, city in rows:
        location = f"{city}, {region}" if city and region else ip_address
        findings.append({
            "finding_type": "suspicious_login",
            "severity":     "medium",
            "entity_type":  "user",
            "entity_id":    user_id,
            "description":  (
                f"Successful login from unrecognized location: "
                f"{ip_address} ({location})."
            ),
        })

    return findings
