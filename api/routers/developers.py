# api/routers/developers.py
"""Active sessions, event feed, and event-type breakdown for the Developers page."""
from fastapi import APIRouter, Query
from database import Db

router = APIRouter(prefix="/api/developers", tags=["developers"])


@router.get("/sessions")
def get_active_sessions():
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT ds.id, d.name, d.username, d.team, ds.login_time
                FROM developer_sessions ds
                JOIN developers d ON d.id = ds.developer_id
                WHERE ds.logout_time IS NULL
                ORDER BY ds.login_time DESC
            """)
            rows = cur.fetchall()

    return [
        {
            "session_id": r[0],
            "name":       r[1],
            "username":   r[2],
            "team":       r[3],
            "login_time": r[4].isoformat(),
        }
        for r in rows
    ]


@router.get("/events")
def get_dev_events(limit: int = Query(default=50, ge=1, le=200)):
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT de.time, d.name, d.username, d.team,
                       de.event_type, de.target_service, de.description
                FROM developer_events de
                JOIN developers d ON d.id = de.developer_id
                ORDER BY de.time DESC
                LIMIT %s
            """, (limit,))
            rows = cur.fetchall()

    return [
        {
            "time":           r[0].isoformat(),
            "name":           r[1],
            "username":       r[2],
            "team":           r[3],
            "event_type":     r[4],
            "target_service": r[5],
            "description":    r[6],
        }
        for r in rows
    ]


@router.get("/event-breakdown")
def get_event_breakdown():
    """Event type counts for the last 24 hours."""
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT event_type, COUNT(*) AS cnt
                FROM developer_events
                WHERE time >= NOW() - INTERVAL '24 hours'
                GROUP BY event_type
                ORDER BY cnt DESC
            """)
            rows = cur.fetchall()

    return [{"event_type": r[0], "count": int(r[1])} for r in rows]
