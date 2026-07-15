# api/routers/anomalies.py
"""
Filterable findings list, resolve action, and 7×24 activity heatmap for the Anomalies page.
"""
from fastapi import APIRouter, Query, HTTPException
from database import Db

router = APIRouter(prefix="/api/anomalies", tags=["anomalies"])


@router.get("")
def get_anomalies(
    resolved: bool | None = Query(default=None),
    severity: str | None  = Query(default=None),
    limit:    int         = Query(default=100, ge=1, le=500),
):
    filters = []
    params: list = []

    if resolved is not None:
        filters.append("resolved = %s")
        params.append(resolved)
    if severity:
        filters.append("severity = %s")
        params.append(severity)

    where = ("WHERE " + " AND ".join(filters)) if filters else ""
    params.append(limit)

    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT id, detected_at, finding_type, severity,
                       entity_type, entity_id, description, resolved, resolved_at
                FROM anomaly_findings
                {where}
                ORDER BY detected_at DESC
                LIMIT %s
            """, params)
            rows = cur.fetchall()

    return [
        {
            "id":           r[0],
            "detected_at":  r[1].isoformat(),
            "finding_type": r[2],
            "severity":     r[3],
            "entity_type":  r[4],
            "entity_id":    r[5],
            "description":  r[6],
            "resolved":     r[7],
            "resolved_at":  r[8].isoformat() if r[8] else None,
        }
        for r in rows
    ]


@router.patch("/{finding_id}/resolve")
def resolve_finding(finding_id: int):
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE anomaly_findings
                SET resolved = TRUE, resolved_at = NOW()
                WHERE id = %s AND resolved = FALSE
                RETURNING id
            """, (finding_id,))
            row = cur.fetchone()
            conn.commit()

    if not row:
        raise HTTPException(status_code=404, detail="Finding not found or already resolved")
    return {"id": row[0], "resolved": True}


@router.get("/heatmap")
def get_anomaly_heatmap(days: int = Query(default=30, ge=1, le=90)):
    """
    Returns a 7×24 matrix of anomaly counts grouped by day-of-week and hour.

    Response shape:
      {
        "cells": [{"dow": 0, "hour": 0, "count": 5, "severity_max": "high"}, …],
        "max_count": 12
      }

    dow: 0=Sunday … 6=Saturday  (PostgreSQL EXTRACT(DOW) convention)
    hour: 0–23 UTC

    Used by the heatmap grid on the Anomalies page to show when anomalies
    tend to cluster (e.g. high fraud activity on weekday mornings).
    """
    with Db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    EXTRACT(DOW  FROM detected_at)::int AS dow,
                    EXTRACT(HOUR FROM detected_at)::int AS hour,
                    COUNT(*)                            AS cnt,
                    MAX(CASE severity
                        WHEN 'critical' THEN 4
                        WHEN 'high'     THEN 3
                        WHEN 'medium'   THEN 2
                        WHEN 'low'      THEN 1
                        ELSE 0 END)                     AS sev_rank
                FROM anomaly_findings
                WHERE detected_at >= NOW() - INTERVAL '1 day' * %s
                GROUP BY dow, hour
                ORDER BY dow, hour
            """, (days,))
            rows = cur.fetchall()

    _SEV = {4: "critical", 3: "high", 2: "medium", 1: "low", 0: "low"}

    cells = [
        {
            "dow":          r[0],
            "hour":         r[1],
            "count":        int(r[2]),
            "severity_max": _SEV.get(r[3], "low"),
        }
        for r in rows
    ]

    max_count = max((c["count"] for c in cells), default=0)
    return {"cells": cells, "max_count": max_count}
