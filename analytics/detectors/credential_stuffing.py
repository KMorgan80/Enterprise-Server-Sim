# analytics/detectors/credential_stuffing.py
"""
Detects credential stuffing attacks.

Credential stuffing differs from both brute force and slow brute force:

  brute_force       — many attempts from ONE IP against one user (fast burst)
  slow_brute_force  — few attempts from ONE IP against one user (slow accumulation)
  credential_stuffing — few attempts from MANY IPs against one user

Attackers use a botnet where each node sends only 1–3 login failures so no
individual IP triggers burst or rate-limit detection.  The aggregate pattern —
≥5 distinct unknown IPs all targeting the same user within an hour — is the
tell-tale signature.

Severity thresholds:
  medium   ≥  5 distinct IPs in 1 hour
  high     ≥ 10 distinct IPs in 1 hour
  critical ≥ 20 distinct IPs in 1 hour

IPs that appear in the user's known_locations are excluded to avoid false
positives from legitimate multi-device users.
"""
from datetime import timedelta

_QUERY = """
    SELECT
        le.user_id,
        COUNT(DISTINCT le.ip_address) AS ip_count,
        COUNT(*)                      AS attempt_count
    FROM login_events le
    LEFT JOIN user_known_locations ukl
           ON ukl.user_id    = le.user_id
          AND ukl.ip_address = le.ip_address
    WHERE le.time    > %s
      AND le.success = FALSE
      AND ukl.id     IS NULL
    GROUP BY le.user_id
    HAVING COUNT(DISTINCT le.ip_address) >= 5
    ORDER BY ip_count DESC
"""


def detect(conn, sim_now, cfg) -> list:
    """
    Returns one finding per user targeted by ≥5 distinct unknown IPs in the
    last 1 sim-hour.
    """
    cutoff = sim_now - timedelta(hours=1)

    with conn.cursor() as cur:
        cur.execute(_QUERY, (cutoff,))
        rows = cur.fetchall()

    findings = []
    for user_id, ip_count, attempt_count in rows:
        if ip_count >= 20:
            severity = "critical"
        elif ip_count >= 10:
            severity = "high"
        else:
            severity = "medium"

        findings.append({
            "finding_type": "credential_stuffing",
            "severity":     severity,
            "entity_type":  "user",
            "entity_id":    user_id,
            "description":  (
                f"Credential stuffing detected: {attempt_count} failed login "
                f"attempts from {ip_count} distinct unknown IPs against this "
                f"account in the last hour. Distributed botnet pattern — each "
                f"individual IP stays below burst-detection thresholds."
            ),
        })

    return findings
