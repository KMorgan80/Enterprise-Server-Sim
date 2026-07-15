# analytics/detectors/data_exfiltration.py
"""
Detects bulk data exfiltration via mass report exports.

A session that generates 6 or more "report_export" events within a 15-minute
sim-time window is highly anomalous.  Legitimate users export reports, but not
at that frequency in a short burst.  This pattern matches the exfil injection
in generators/user_events.py (burst of 6–10 report_export events per trigger).

Severity thresholds:
  medium   ≥  6 exports in 15 min
  high     ≥ 12 exports in 15 min
  critical ≥ 20 exports in 15 min

The finding is attached to the user (entity_type="user") rather than the
session because sessions are transient — the user account is the persistent
risk entity.
"""
from datetime import timedelta

_QUERY = """
    SELECT ue.user_id, ue.session_id, COUNT(*) AS export_count
    FROM user_events ue
    WHERE ue.time      > %s
      AND ue.event_type = 'report_export'
    GROUP BY ue.user_id, ue.session_id
    HAVING COUNT(*) >= 6
    ORDER BY export_count DESC
"""


def detect(conn, sim_now, cfg) -> list:
    """
    Returns one finding per (user, session) pair with ≥6 report_export events
    in the last 15 sim-minutes.
    """
    cutoff = sim_now - timedelta(minutes=15)

    with conn.cursor() as cur:
        cur.execute(_QUERY, (cutoff,))
        rows = cur.fetchall()

    findings = []
    for user_id, session_id, export_count in rows:
        if export_count >= 20:
            severity = "critical"
        elif export_count >= 12:
            severity = "high"
        else:
            severity = "medium"

        findings.append({
            "finding_type": "data_exfiltration",
            "severity":     severity,
            "entity_type":  "user",
            "entity_id":    user_id,
            "description":  (
                f"Possible data exfiltration: user generated {export_count} report "
                f"exports in the last 15 minutes (session {session_id}). "
                f"Bulk export volume far exceeds normal usage patterns."
            ),
        })

    return findings
