# analytics/detectors/correlated_attack.py
"""
Detects correlated multi-stage attack chains.

Real attacks rarely produce a single anomaly signal — a compromised account
typically generates a suspicious login, then an off-hours access, then a data
exfiltration burst.  Each individual signal might be rated medium severity, but
seeing two or more distinct finding types against the same user within a short
window is a strong signal of an active, in-progress compromise.

This detector queries the anomaly_findings table itself rather than raw event
tables.  It looks for users who have accumulated 2 or more distinct finding
types (from other detectors) within the last 30 sim-minutes and have not had
those findings resolved.

Severity:
  high       2 distinct finding types in 30 min
  critical   3 or more distinct finding types in 30 min

The correlated_attack finding type is excluded from the input query to prevent
self-referential chains (a correlated_attack finding triggering another one).
"""
from datetime import timedelta

_QUERY = """
    SELECT
        entity_id,
        COUNT(DISTINCT finding_type)                            AS type_count,
        STRING_AGG(DISTINCT finding_type, ', ' ORDER BY finding_type) AS types
    FROM anomaly_findings
    WHERE entity_type   = 'user'
      AND resolved      = FALSE
      AND detected_at   > %s
      AND finding_type != 'correlated_attack'
    GROUP BY entity_id
    HAVING COUNT(DISTINCT finding_type) >= 2
    ORDER BY type_count DESC
"""


def detect(conn, sim_now, cfg) -> list:
    """
    Returns one finding per user who has 2+ distinct unresolved finding types
    within the last 30 sim-minutes.
    """
    cutoff = sim_now - timedelta(minutes=30)

    with conn.cursor() as cur:
        cur.execute(_QUERY, (cutoff,))
        rows = cur.fetchall()

    findings = []
    for user_id, type_count, types_str in rows:
        severity = "critical" if type_count >= 3 else "high"

        findings.append({
            "finding_type": "correlated_attack",
            "severity":     severity,
            "entity_type":  "user",
            "entity_id":    user_id,
            "description":  (
                f"Correlated attack chain detected: user triggered {type_count} "
                f"distinct anomaly types within 30 minutes: {types_str}. "
                f"Multi-signal pattern strongly indicates active account compromise."
            ),
        })

    return findings
