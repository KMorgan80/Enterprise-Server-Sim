# api/routers/servers.py
"""
Server list, per-server metric history, and topology graph for the Servers page.
"""
from fastapi import APIRouter, Query
from database import Db

router = APIRouter(prefix="/api/servers", tags=["servers"])


@router.get("")
def list_servers():
    """All servers with their most recent health status and metric snapshot."""
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    s.id, s.name, s.service_type, s.environment, s.is_active,
                    sm.cpu_percent, sm.memory_percent, sm.disk_percent,
                    sm.network_io_mbps, sm.is_degraded, sm.time AS metric_time,
                    she.status, she.triggered_by
                FROM servers s
                LEFT JOIN LATERAL (
                    SELECT cpu_percent, memory_percent, disk_percent,
                           network_io_mbps, is_degraded, time
                    FROM server_metrics
                    WHERE server_id = s.id
                    ORDER BY time DESC
                    LIMIT 1
                ) sm ON TRUE
                LEFT JOIN LATERAL (
                    SELECT status, triggered_by
                    FROM service_health_events
                    WHERE server_id = s.id
                    ORDER BY time DESC
                    LIMIT 1
                ) she ON TRUE
                ORDER BY s.environment, s.service_type, s.name
            """)
            rows = cur.fetchall()

    return [
        {
            "id":             r[0],
            "name":           r[1],
            "service_type":   r[2],
            "environment":    r[3],
            "is_active":      r[4],
            "cpu_percent":    float(r[5])  if r[5]  is not None else None,
            "memory_percent": float(r[6])  if r[6]  is not None else None,
            "disk_percent":   float(r[7])  if r[7]  is not None else None,
            "network_io_mbps":float(r[8])  if r[8]  is not None else None,
            "is_degraded":    r[9],
            "metric_time":    r[10].isoformat() if r[10] else None,
            "status":         r[11] or "healthy",
            "triggered_by":   r[12],
        }
        for r in rows
    ]


@router.get("/topology")
def get_topology():
    """
    Returns nodes (servers with latest status) and edges (dependency links)
    for the SVG topology diagram.

    Nodes include a "layer" hint (0–4) for the layered layout:
      0 — database (primary source of truth)
      1 — cache + auth (shared services)
      2 — web (front-facing)
      3 — workers (background processing)
      4 — staging (isolated)
    """
    _LAYER = {
        "database":   0,
        "cache":      1,
        "auth":       1,
        "web":        2,
        "worker":     3,
    }

    with Db() as conn:
        with conn.cursor() as cur:
            # Nodes: all servers with latest status
            cur.execute("""
                SELECT
                    s.id, s.name, s.service_type, s.environment, s.is_active,
                    she.status
                FROM servers s
                LEFT JOIN LATERAL (
                    SELECT status
                    FROM service_health_events
                    WHERE server_id = s.id
                    ORDER BY time DESC
                    LIMIT 1
                ) she ON TRUE
                ORDER BY s.service_type, s.name
            """)
            server_rows = cur.fetchall()

            # Edges: server_dependencies with upstream/downstream names
            cur.execute("""
                SELECT u.name AS upstream, d.name AS downstream
                FROM server_dependencies sd
                JOIN servers u ON u.id = sd.upstream_id
                JOIN servers d ON d.id = sd.downstream_id
            """)
            dep_rows = cur.fetchall()

    nodes = [
        {
            "id":           r[0],
            "name":         r[1],
            "service_type": r[2],
            "environment":  r[3],
            "is_active":    r[4],
            "status":       r[5] or "healthy",
            "layer":        4 if r[3] == "staging" else _LAYER.get(r[2], 2),
        }
        for r in server_rows
    ]

    edges = [
        {"upstream": r[0], "downstream": r[1]}
        for r in dep_rows
    ]

    return {"nodes": nodes, "edges": edges}


@router.get("/{server_id}/metrics")
def get_server_metrics(
    server_id: int,
    minutes: int = Query(default=30, ge=5, le=360),
):
    """Time-series metric readings for one server over the last N minutes."""
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT time, cpu_percent, memory_percent,
                       disk_percent, network_io_mbps, is_degraded
                FROM server_metrics
                WHERE server_id = %s
                  AND time >= NOW() - INTERVAL '1 minute' * %s
                ORDER BY time ASC
            """, (server_id, minutes))
            rows = cur.fetchall()

    return [
        {
            "time":           r[0].isoformat(),
            "cpu_percent":    float(r[1]),
            "memory_percent": float(r[2]),
            "disk_percent":   float(r[3]),
            "network_io_mbps":float(r[4]),
            "is_degraded":    r[5],
        }
        for r in rows
    ]
