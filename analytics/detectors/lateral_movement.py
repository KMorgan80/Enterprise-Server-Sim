# analytics/detectors/lateral_movement.py
"""
Detects lateral movement — one IP address targeting multiple distinct user accounts.

When a single IP generates login attempts against 3 or more distinct users
within a 15-minute sim-time window, it strongly suggests an attacker pivoting
across accounts after compromising the network or obtaining a credential list.

Severity thresholds:
  medium   ≥ 3 distinct users
  high     ≥ 5 distinct users
  critical ≥ 8 distinct users

Only IPs not in any user's known_locations are flagged — internal multi-tenant
VPN ranges share IPs legitimately and must not be flagged.
"""
from datetime import timedelta

_QUERY = """
    SELECT le.ip_address, COUNT(DISTINCT le.user_id) AS user_count, COUNT(*) AS attempt_count
    FROM login_events le
    LEFT JOIN user_known_locations ukl ON ukl.ip_address = le.ip_address
    WHERE le.time > %s
      AND ukl.id  IS NULL
    GROUP BY le.ip_address
    HAVING COUNT(DISTINCT le.user_id) >= 3
    ORDER BY user_count DESC
"""


def detect(conn, sim_now, cfg) -> list:
    """
    Returns one finding per IP address that contacted 3+ distinct users in the
    last 15 sim-minutes from an address not in any user's known_locations.
    """
    cutoff = sim_now - timedelta(minutes=15)

    with conn.cursor() as cur:
        cur.execute(_QUERY, (cutoff,))
        rows = cur.fetchall()

    findings = []
    for ip_address, user_count, attempt_count in rows:
        if user_count >= 8:
            severity = "critical"
        elif user_count >= 5:
            severity = "high"
        else:
            severity = "medium"

        findings.append({
            "finding_type": "lateral_movement",
            "severity":     severity,
            "entity_type":  "network",
            "entity_id":    None,
            "description":  (
                f"Lateral movement detected: IP {ip_address} made {attempt_count} "
                f"login attempt(s) across {user_count} distinct user accounts in "
                f"the last 15 minutes. Possible credential pivot or account takeover."
            ),
        })

    return findings
