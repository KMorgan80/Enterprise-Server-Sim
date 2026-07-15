# api/routers/tenants.py
"""
Endpoints for tenant/client activity data.

Provides per-tenant activity breakdowns for the Users page tenant filter and
the tenant activity chart.  Tenants are the organisational clients that own
groups of users (Acme Corp, Globex Inc, etc.).
"""
from fastapi import APIRouter, Query
from database import Db

router = APIRouter(prefix="/api/tenants", tags=["tenants"])


@router.get("")
def get_tenants():
    """Return all tenants with basic metadata and current user counts."""
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    t.id,
                    t.name,
                    t.plan,
                    t.created_at,
                    COUNT(u.id)                                        AS total_users,
                    COUNT(us.id) FILTER (WHERE us.logout_time IS NULL) AS active_sessions
                FROM tenants t
                LEFT JOIN users u  ON u.tenant_id  = t.id
                LEFT JOIN user_sessions us ON us.user_id = u.id
                GROUP BY t.id, t.name, t.plan, t.created_at
                ORDER BY t.name
            """)
            rows = cur.fetchall()

    return [
        {
            "id":              r[0],
            "name":            r[1],
            "plan":            r[2],
            "created_at":      r[3].isoformat(),
            "total_users":     int(r[4]),
            "active_sessions": int(r[5]),
        }
        for r in rows
    ]


@router.get("/activity")
def get_tenant_activity(hours: int = Query(default=1, ge=1, le=24)):
    """
    Per-tenant event counts and active session counts for the last N hours.

    Returns one object per tenant with total events, session count, and a
    breakdown of event types — useful for the tenant comparison bar chart.
    """
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    t.id,
                    t.name,
                    t.plan,
                    COUNT(ue.time)                                         AS event_count,
                    COUNT(DISTINCT us.id) FILTER (WHERE us.logout_time IS NULL) AS active_sessions
                FROM tenants t
                LEFT JOIN users u        ON u.tenant_id    = t.id
                LEFT JOIN user_sessions us ON us.user_id   = u.id
                LEFT JOIN user_events ue
                       ON ue.user_id = u.id
                      AND ue.time >= NOW() - INTERVAL '1 hour' * %s
                GROUP BY t.id, t.name, t.plan
                ORDER BY event_count DESC
            """, (hours,))
            summary_rows = cur.fetchall()

            # Per-tenant event type breakdown.
            cur.execute("""
                SELECT
                    t.id          AS tenant_id,
                    ue.event_type,
                    COUNT(*)      AS cnt
                FROM tenants t
                JOIN users u        ON u.tenant_id  = t.id
                JOIN user_events ue ON ue.user_id   = u.id
                WHERE ue.time >= NOW() - INTERVAL '1 hour' * %s
                GROUP BY t.id, ue.event_type
                ORDER BY t.id, cnt DESC
            """, (hours,))
            type_rows = cur.fetchall()

    # Build event-type breakdown per tenant.
    breakdown: dict[int, dict] = {}
    for tid, etype, cnt in type_rows:
        if tid not in breakdown:
            breakdown[tid] = {}
        breakdown[tid][etype] = int(cnt)

    return [
        {
            "id":              r[0],
            "name":            r[1],
            "plan":            r[2],
            "event_count":     int(r[3]),
            "active_sessions": int(r[4]),
            "event_breakdown": breakdown.get(r[0], {}),
        }
        for r in summary_rows
    ]
