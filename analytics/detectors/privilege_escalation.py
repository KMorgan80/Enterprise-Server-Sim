# analytics/detectors/privilege_escalation.py
"""
Detects unauthorised privilege escalation via config changes on production databases.

A developer issuing a "config_change" event targeting a production database
server is a high-severity finding.  Legitimate config changes on production
databases should go through a change management process and are rare during
normal operations.

All findings are "high" severity.  The description includes the specific
target service and the event description so the analyst can quickly assess
whether it is a known-good change or suspicious.
"""
from datetime import timedelta

# Join developer_events to servers to filter for production database targets.
_QUERY = """
    SELECT de.developer_id, de.target_service, de.description, de.time
    FROM developer_events de
    JOIN servers s
      ON s.name         = de.target_service
     AND s.service_type = 'database'
     AND s.environment  = 'production'
    WHERE de.event_type = 'config_change'
      AND de.time       > %s
    ORDER BY de.time DESC
"""


def detect(conn, sim_now, cfg) -> list:
    """
    Returns one finding per developer_event that is a config_change on a
    production database server in the last 1 sim-hour.
    """
    cutoff = sim_now - timedelta(hours=1)

    with conn.cursor() as cur:
        cur.execute(_QUERY, (cutoff,))
        rows = cur.fetchall()

    findings = []
    for developer_id, target_service, description, event_time in rows:
        findings.append({
            "finding_type": "privilege_escalation",
            "severity":     "high",
            "entity_type":  "developer",
            "entity_id":    developer_id,
            "description":  (
                f"Privilege escalation attempt: config_change on production database "
                f"'{target_service}' at {event_time.strftime('%H:%M:%S UTC')}. "
                f"Action: \"{description}\". "
                f"Unauthorised production DB config changes may indicate account compromise."
            ),
        })

    return findings
