# api/routers/incidents.py
"""
Endpoints for the incidents table — open operational incidents and history.

Incidents are opened automatically by main.py when a server transitions to
"warning" or "critical" health state, and resolved when the server recovers
or when a developer deploys to the affected service.  The API allows the
dashboard to display current open incidents and recent incident history.
"""
from fastapi import APIRouter, Query
from database import Db

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


@router.get("")
def get_open_incidents():
    """
    Return all currently open incidents ordered by severity (critical first)
    then by open time (most recent first).
    """
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    i.id,
                    i.opened_at,
                    i.severity,
                    i.triggered_by,
                    i.status,
                    s.name           AS server_name,
                    s.service_type,
                    s.environment
                FROM incidents i
                JOIN servers s ON s.id = i.server_id
                WHERE i.status = 'open'
                ORDER BY
                    CASE i.severity WHEN 'critical' THEN 0 WHEN 'warning' THEN 1 ELSE 2 END,
                    i.opened_at DESC
            """)
            rows = cur.fetchall()

    return [
        {
            "id":           r[0],
            "opened_at":    r[1].isoformat(),
            "severity":     r[2],
            "triggered_by": r[3],
            "status":       r[4],
            "server_name":  r[5],
            "service_type": r[6],
            "environment":  r[7],
            "duration_seconds": None,   # open incidents have no duration yet
        }
        for r in rows
    ]


@router.get("/history")
def get_incident_history(
    limit: int = Query(default=50, ge=1, le=200),
    days:  int = Query(default=7,  ge=1, le=30),
):
    """
    Return resolved incidents from the last N days (default 7).
    Ordered most-recent first.
    """
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    i.id,
                    i.opened_at,
                    i.resolved_at,
                    i.severity,
                    i.triggered_by,
                    i.status,
                    s.name           AS server_name,
                    s.service_type,
                    s.environment,
                    EXTRACT(EPOCH FROM (i.resolved_at - i.opened_at)) AS duration_seconds
                FROM incidents i
                JOIN servers s ON s.id = i.server_id
                WHERE i.status = 'resolved'
                  AND i.opened_at >= NOW() - INTERVAL '1 day' * %s
                ORDER BY i.opened_at DESC
                LIMIT %s
            """, (days, limit))
            rows = cur.fetchall()

    return [
        {
            "id":               r[0],
            "opened_at":        r[1].isoformat(),
            "resolved_at":      r[2].isoformat() if r[2] else None,
            "severity":         r[3],
            "triggered_by":     r[4],
            "status":           r[5],
            "server_name":      r[6],
            "service_type":     r[7],
            "environment":      r[8],
            "duration_seconds": int(r[9]) if r[9] is not None else None,
        }
        for r in rows
    ]
