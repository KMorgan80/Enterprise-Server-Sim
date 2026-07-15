# analytics/detectors/brute_force.py
"""
Detects brute-force login attacks.

Looks for a high volume of failed logins targeting the same (user, IP) pair
within a configurable window (default 5 minutes, tunable via sim_control).
Severity scales with attempt count:
  medium   ≥  5 attempts
  high     ≥ 10 attempts
  critical ≥ 20 attempts
"""
from datetime import timedelta

_QUERY = """
    SELECT user_id, ip_address, COUNT(*) AS attempt_count
    FROM login_events
    WHERE time    > %s
      AND success = FALSE
    GROUP BY user_id, ip_address
    HAVING COUNT(*) >= 5
"""


def detect(conn, sim_now, cfg) -> list:
    """
    Returns one finding per (user_id, ip_address) pair that exceeds the
    attempt threshold within the detection window.

    Window duration is read from cfg['brute_force_window_minutes'] so it can
    be tuned live from the Config page without restarting the container.
    """
    window_minutes = int(cfg.get("brute_force_window_minutes", 5))
    cutoff         = sim_now - timedelta(minutes=window_minutes)

    with conn.cursor() as cur:
        cur.execute(_QUERY, (cutoff,))
        rows = cur.fetchall()

    findings = []
    for user_id, ip_address, count in rows:
        if count >= 20:
            severity = "critical"
        elif count >= 10:
            severity = "high"
        else:
            severity = "medium"

        findings.append({
            "finding_type": "brute_force",
            "severity":     severity,
            "entity_type":  "user",
            "entity_id":    user_id,
            "description":  (
                f"Brute force attack detected: {count} failed login attempts "
                f"from {ip_address} in the last {window_minutes} minutes."
            ),
        })

    return findings
