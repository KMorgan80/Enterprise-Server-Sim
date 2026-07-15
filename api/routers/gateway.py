# api/routers/gateway.py
"""Current readings and time-series history for the Gateway Metrics page."""
from fastapi import APIRouter, Query
from database import Db

router = APIRouter(prefix="/api/gateway", tags=["gateway"])


@router.get("/current")
def get_current():
    """Latest gateway metrics reading per active web/auth server."""
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT s.id, s.name, s.service_type,
                       gm.requests_per_sec, gm.error_rate, gm.latency_ms, gm.time
                FROM servers s
                LEFT JOIN LATERAL (
                    SELECT requests_per_sec, error_rate, latency_ms, time
                    FROM gateway_metrics
                    WHERE server_id = s.id
                    ORDER BY time DESC
                    LIMIT 1
                ) gm ON TRUE
                WHERE s.is_active = TRUE
                  AND s.service_type IN ('web', 'auth')
                ORDER BY s.service_type, s.name
            """)
            rows = cur.fetchall()

    return [
        {
            "id":               r[0],
            "name":             r[1],
            "service_type":     r[2],
            "requests_per_sec": float(r[3]) if r[3] is not None else None,
            "error_rate":       float(r[4]) if r[4] is not None else None,
            "latency_ms":       float(r[5]) if r[5] is not None else None,
            "time":             r[6].isoformat() if r[6] else None,
        }
        for r in rows
    ]


@router.get("/history")
def get_history(minutes: int = Query(default=30, ge=5, le=360)):
    """Time-series gateway metrics for all web/auth servers over the last N minutes."""
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT gm.time, s.name, s.service_type,
                       gm.requests_per_sec, gm.error_rate, gm.latency_ms
                FROM gateway_metrics gm
                JOIN servers s ON s.id = gm.server_id
                WHERE gm.time >= NOW() - INTERVAL '1 minute' * %s
                  AND s.service_type IN ('web', 'auth')
                ORDER BY gm.time ASC
            """, (minutes,))
            rows = cur.fetchall()

    return [
        {
            "time":             r[0].isoformat(),
            "server":           r[1],
            "service_type":     r[2],
            "requests_per_sec": float(r[3]),
            "error_rate":       float(r[4]),
            "latency_ms":       float(r[5]),
        }
        for r in rows
    ]
