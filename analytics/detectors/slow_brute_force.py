# analytics/detectors/slow_brute_force.py
"""
Detects low-and-slow password spraying / slow brute-force attacks.

Unlike the brute_force detector (which catches rapid bursts in a short window),
this detector looks for sustained low-volume failure campaigns over a 24-hour
sim-time window.  An attacker using this technique generates 1–2 failures per
tick, staying under the threshold that triggers real-time alerts while slowly
accumulating attempts.

Detection criteria:
  - Same (user, IP) pair
  - ≥ 15 failed logins in the last 24 sim-hours
  - IP not in the user's known_locations (eliminates legitimate MFA failures)

Severity thresholds:
  medium   ≥ 15 failures in 24 h
  high     ≥ 40 failures in 24 h
  critical ≥ 80 failures in 24 h
"""
from datetime import timedelta

_QUERY = """
    SELECT le.user_id, le.ip_address, COUNT(*) AS failure_count
    FROM login_events le
    LEFT JOIN user_known_locations ukl
           ON ukl.user_id    = le.user_id
          AND ukl.ip_address = le.ip_address
    WHERE le.time    > %s
      AND le.success = FALSE
      AND ukl.id     IS NULL
    GROUP BY le.user_id, le.ip_address
    HAVING COUNT(*) >= 15
    ORDER BY failure_count DESC
"""


def detect(conn, sim_now, cfg) -> list:
    """
    Returns one finding per (user, IP) pair with ≥15 failures from an unknown
    IP in the last 24 sim-hours.
    """
    cutoff = sim_now - timedelta(hours=24)

    with conn.cursor() as cur:
        cur.execute(_QUERY, (cutoff,))
        rows = cur.fetchall()

    findings = []
    for user_id, ip_address, failure_count in rows:
        if failure_count >= 80:
            severity = "critical"
        elif failure_count >= 40:
            severity = "high"
        else:
            severity = "medium"

        findings.append({
            "finding_type": "slow_brute_force",
            "severity":     severity,
            "entity_type":  "user",
            "entity_id":    user_id,
            "description":  (
                f"Slow brute-force / password spraying detected: {failure_count} "
                f"failed logins from {ip_address} against this account over the "
                f"last 24 hours. Low rate designed to evade burst-detection thresholds."
            ),
        })

    return findings
