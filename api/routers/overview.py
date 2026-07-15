# api/routers/overview.py
"""Summary counts and recent-event feeds for the Overview dashboard page."""
from fastapi import APIRouter
from database import Db

router = APIRouter(prefix="/api/overview", tags=["overview"])


@router.get("/summary")
def get_summary():
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM user_sessions WHERE logout_time IS NULL")
            active_users = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM developer_sessions WHERE logout_time IS NULL")
            active_devs = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM servers WHERE is_active = TRUE")
            online_servers = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM anomaly_findings WHERE resolved = FALSE")
            unresolved_anomalies = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM anomaly_findings WHERE resolved = FALSE AND severity IN ('high','critical')")
            critical_alerts = cur.fetchone()[0]

    return {
        "active_users":        active_users,
        "active_devs":         active_devs,
        "online_servers":      online_servers,
        "unresolved_anomalies": unresolved_anomalies,
        "critical_alerts":     critical_alerts,
    }


@router.get("/server-health")
def get_server_health():
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT s.id, s.name, s.service_type, s.environment,
                       she.status, she.triggered_by, she.time
                FROM servers s
                LEFT JOIN LATERAL (
                    SELECT status, triggered_by, time
                    FROM service_health_events
                    WHERE server_id = s.id
                    ORDER BY time DESC
                    LIMIT 1
                ) she ON TRUE
                WHERE s.is_active = TRUE
                ORDER BY s.environment, s.service_type, s.name
            """)
            rows = cur.fetchall()

    return [
        {
            "id":           r[0],
            "name":         r[1],
            "service_type": r[2],
            "environment":  r[3],
            "status":       r[4] or "healthy",
            "triggered_by": r[5],
            "last_updated": r[6].isoformat() if r[6] else None,
        }
        for r in rows
    ]


@router.get("/recent-logins")
def get_recent_logins():
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT le.time, u.username, u.department,
                       le.ip_address, le.region, le.city,
                       le.success, le.failure_reason
                FROM login_events le
                JOIN users u ON u.id = le.user_id
                ORDER BY le.time DESC
                LIMIT 20
            """)
            rows = cur.fetchall()

    return [
        {
            "time":           r[0].isoformat(),
            "username":       r[1],
            "department":     r[2],
            "ip_address":     r[3],
            "region":         r[4],
            "city":           r[5],
            "success":        r[6],
            "failure_reason": r[7],
        }
        for r in rows
    ]
