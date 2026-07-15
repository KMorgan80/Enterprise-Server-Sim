# api/routers/users.py
"""
Active sessions, event feed, department activity, and user detail for the Users page.

New endpoints added in Phase 5:
  GET /api/users/list             — all users with tenant info and status
  GET /api/users/{user_id}        — full user detail: profile + sessions + events + findings
  GET /api/users/sessions         — updated to include tenant name
"""
from fastapi import APIRouter, Query, HTTPException
from database import Db

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/sessions")
def get_active_sessions():
    """Return all currently active user sessions with tenant information."""
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    us.id, u.id AS user_id, u.username, u.department,
                    t.name AS tenant_name,
                    us.ip_address, us.region, us.city, us.login_time
                FROM user_sessions us
                JOIN users u ON u.id = us.user_id
                LEFT JOIN tenants t ON t.id = u.tenant_id
                WHERE us.logout_time IS NULL
                ORDER BY us.login_time DESC
            """)
            rows = cur.fetchall()

    return [
        {
            "session_id":  r[0],
            "user_id":     r[1],
            "username":    r[2],
            "department":  r[3],
            "tenant":      r[4],
            "ip_address":  r[5],
            "region":      r[6],
            "city":        r[7],
            "login_time":  r[8].isoformat(),
        }
        for r in rows
    ]


@router.get("/list")
def get_users(tenant_id: int | None = Query(default=None)):
    """
    Return all users with their tenant and current active-session status.

    Optional ?tenant_id= filter narrows to a single tenant.
    """
    params: list = []
    where  = ""
    if tenant_id is not None:
        where  = "WHERE u.tenant_id = %s"
        params = [tenant_id]

    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT
                    u.id, u.username, u.email, u.department, u.is_active,
                    t.id   AS tenant_id,
                    t.name AS tenant_name,
                    t.plan AS tenant_plan,
                    COUNT(us.id) FILTER (WHERE us.logout_time IS NULL) AS active_sessions
                FROM users u
                LEFT JOIN tenants t ON t.id = u.tenant_id
                LEFT JOIN user_sessions us ON us.user_id = u.id
                {where}
                GROUP BY u.id, u.username, u.email, u.department, u.is_active,
                         t.id, t.name, t.plan
                ORDER BY u.username
            """, params)
            rows = cur.fetchall()

    return [
        {
            "id":             r[0],
            "username":       r[1],
            "email":          r[2],
            "department":     r[3],
            "is_active":      r[4],
            "tenant_id":      r[5],
            "tenant":         r[6],
            "plan":           r[7],
            "active_session": int(r[8]) > 0,
        }
        for r in rows
    ]


@router.get("/events")
def get_user_events(limit: int = Query(default=50, ge=1, le=200)):
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT ue.time, u.username, u.department,
                       ue.event_type, ue.resource
                FROM user_events ue
                JOIN users u ON u.id = ue.user_id
                ORDER BY ue.time DESC
                LIMIT %s
            """, (limit,))
            rows = cur.fetchall()

    return [
        {
            "time":       r[0].isoformat(),
            "username":   r[1],
            "department": r[2],
            "event_type": r[3],
            "resource":   r[4],
        }
        for r in rows
    ]


@router.get("/department-activity")
def get_department_activity():
    """Event counts by department over the last hour."""
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT u.department, ue.event_type, COUNT(*) AS cnt
                FROM user_events ue
                JOIN users u ON u.id = ue.user_id
                WHERE ue.time >= NOW() - INTERVAL '1 hour'
                GROUP BY u.department, ue.event_type
                ORDER BY u.department, cnt DESC
            """)
            rows = cur.fetchall()

    result: dict[str, dict] = {}
    for dept, event_type, cnt in rows:
        if dept not in result:
            result[dept] = {"department": dept, "total": 0}
        result[dept][event_type] = int(cnt)
        result[dept]["total"] += int(cnt)

    return sorted(result.values(), key=lambda x: x["total"], reverse=True)


@router.get("/{user_id}")
def get_user_detail(user_id: int):
    """
    Full detail view for a single user:
      - Profile (username, department, tenant, known locations)
      - Recent sessions (last 10)
      - Recent events (last 50)
      - Open anomaly findings for this user
    """
    with Db() as conn:
        with conn.cursor() as cur:
            # Profile
            cur.execute("""
                SELECT u.id, u.username, u.email, u.department, u.is_active,
                       u.created_at, t.name AS tenant, t.plan
                FROM users u
                LEFT JOIN tenants t ON t.id = u.tenant_id
                WHERE u.id = %s
            """, (user_id,))
            profile_row = cur.fetchone()
            if not profile_row:
                raise HTTPException(status_code=404, detail="User not found")

            # Known locations
            cur.execute("""
                SELECT ip_address, region, city, is_primary
                FROM user_known_locations
                WHERE user_id = %s
                ORDER BY is_primary DESC, city
            """, (user_id,))
            locations = [
                {"ip_address": r[0], "region": r[1], "city": r[2], "is_primary": r[3]}
                for r in cur.fetchall()
            ]

            # Recent sessions
            cur.execute("""
                SELECT id, login_time, logout_time, ip_address, region, city
                FROM user_sessions
                WHERE user_id = %s
                ORDER BY login_time DESC
                LIMIT 10
            """, (user_id,))
            sessions = [
                {
                    "session_id":  r[0],
                    "login_time":  r[1].isoformat(),
                    "logout_time": r[2].isoformat() if r[2] else None,
                    "ip_address":  r[3],
                    "region":      r[4],
                    "city":        r[5],
                    "active":      r[2] is None,
                }
                for r in cur.fetchall()
            ]

            # Recent events
            cur.execute("""
                SELECT time, event_type, resource
                FROM user_events
                WHERE user_id = %s
                ORDER BY time DESC
                LIMIT 50
            """, (user_id,))
            events = [
                {"time": r[0].isoformat(), "event_type": r[1], "resource": r[2]}
                for r in cur.fetchall()
            ]

            # Open anomaly findings for this user
            cur.execute("""
                SELECT id, detected_at, finding_type, severity, description, resolved
                FROM anomaly_findings
                WHERE entity_type = 'user'
                  AND entity_id   = %s
                ORDER BY detected_at DESC
                LIMIT 20
            """, (user_id,))
            findings = [
                {
                    "id":           r[0],
                    "detected_at":  r[1].isoformat(),
                    "finding_type": r[2],
                    "severity":     r[3],
                    "description":  r[4],
                    "resolved":     r[5],
                }
                for r in cur.fetchall()
            ]

    return {
        "id":          profile_row[0],
        "username":    profile_row[1],
        "email":       profile_row[2],
        "department":  profile_row[3],
        "is_active":   profile_row[4],
        "created_at":  profile_row[5].isoformat(),
        "tenant":      profile_row[6],
        "plan":        profile_row[7],
        "locations":   locations,
        "sessions":    sessions,
        "events":      events,
        "findings":    findings,
    }
