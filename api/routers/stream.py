# api/routers/stream.py
"""
Server-Sent Events (SSE) live feed endpoint.

Streams a rolling mix of recent simulation events to connected dashboard
clients so they get a real-time activity feed without polling individual
endpoints.  Each emitted event is a JSON object with a "type" discriminator.

Architecture:
  The simulator writes to the database; this endpoint polls the database every
  2 seconds for new rows since the last seen timestamp.  This approach requires
  no message broker or shared memory between the simulator and API processes,
  fitting naturally into the existing Docker Compose architecture.

Event types streamed:
  login       — login_events rows (success and failure)
  user_event  — user_events rows (activity events)
  dev_event   — developer_events rows
  health      — service_health_events rows (status transitions)
  incident    — new open incidents

The endpoint borrows a dedicated connection from the pool for the lifetime of
the SSE connection so it does not contend with request connections.  nginx must
be configured with proxy_buffering off on this path — see nginx.conf.
"""
import asyncio
import json
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from database import get_conn, put_conn

router = APIRouter(prefix="/api/stream", tags=["stream"])

# How often (seconds) to poll the DB for new events.
_POLL_INTERVAL = 2.0

# Maximum events per SSE batch to avoid overwhelming slow clients.
_BATCH_LIMIT = 20

# How far back to look on first connection (gives the feed immediate content).
_INITIAL_LOOKBACK = timedelta(seconds=30)


def _fetch_events(conn, since: datetime) -> list[dict]:
    """
    Pull up to _BATCH_LIMIT recent events of each type since `since`.
    Returns a flat list of event dicts sorted by time ascending.
    """
    events = []

    with conn.cursor() as cur:
        # Login events
        cur.execute("""
            SELECT le.time, u.username, u.department,
                   le.ip_address, le.region, le.city,
                   le.success, le.failure_reason
            FROM login_events le
            JOIN users u ON u.id = le.user_id
            WHERE le.time > %s
            ORDER BY le.time ASC
            LIMIT %s
        """, (since, _BATCH_LIMIT))
        for r in cur.fetchall():
            events.append({
                "type":           "login",
                "time":           r[0].isoformat(),
                "username":       r[1],
                "department":     r[2],
                "ip_address":     r[3],
                "region":         r[4],
                "city":           r[5],
                "success":        r[6],
                "failure_reason": r[7],
            })

        # User events
        cur.execute("""
            SELECT ue.time, u.username, u.department,
                   ue.event_type, ue.resource
            FROM user_events ue
            JOIN users u ON u.id = ue.user_id
            WHERE ue.time > %s
            ORDER BY ue.time ASC
            LIMIT %s
        """, (since, _BATCH_LIMIT))
        for r in cur.fetchall():
            events.append({
                "type":       "user_event",
                "time":       r[0].isoformat(),
                "username":   r[1],
                "department": r[2],
                "event_type": r[3],
                "resource":   r[4],
            })

        # Developer events
        cur.execute("""
            SELECT de.time, d.name, d.team, de.event_type, de.target_service, de.description
            FROM developer_events de
            JOIN developers d ON d.id = de.developer_id
            WHERE de.time > %s
            ORDER BY de.time ASC
            LIMIT %s
        """, (since, _BATCH_LIMIT))
        for r in cur.fetchall():
            events.append({
                "type":           "dev_event",
                "time":           r[0].isoformat(),
                "name":           r[1],
                "team":           r[2],
                "event_type":     r[3],
                "target_service": r[4],
                "description":    r[5],
            })

        # Health events
        cur.execute("""
            SELECT she.time, s.name, s.service_type, she.status, she.triggered_by
            FROM service_health_events she
            JOIN servers s ON s.id = she.server_id
            WHERE she.time > %s
            ORDER BY she.time ASC
            LIMIT %s
        """, (since, _BATCH_LIMIT))
        for r in cur.fetchall():
            events.append({
                "type":           "health",
                "time":           r[0].isoformat(),
                "server_name":    r[1],
                "service_type":   r[2],
                "status":         r[3],
                "triggered_by":   r[4],
            })

        # New incidents opened since `since`
        cur.execute("""
            SELECT i.opened_at, s.name, i.severity, i.triggered_by
            FROM incidents i
            JOIN servers s ON s.id = i.server_id
            WHERE i.opened_at > %s
              AND i.status = 'open'
            ORDER BY i.opened_at ASC
            LIMIT %s
        """, (since, _BATCH_LIMIT))
        for r in cur.fetchall():
            events.append({
                "type":         "incident",
                "time":         r[0].isoformat(),
                "server_name":  r[1],
                "severity":     r[2],
                "triggered_by": r[3],
            })

    # Sort all event types together by timestamp.
    events.sort(key=lambda e: e["time"])
    return events


async def _event_generator(request: Request):
    """
    Async generator that yields SSE-formatted data strings.

    Borrows a dedicated DB connection for its lifetime and returns it to the
    pool on disconnect.  Checks request.is_disconnected() to detect client
    disconnects without requiring an explicit cancellation signal.
    """
    conn = get_conn()
    since = datetime.now(timezone.utc) - _INITIAL_LOOKBACK

    try:
        # Initial keepalive comment so the browser registers the connection.
        yield ": connected\n\n"

        while True:
            if await request.is_disconnected():
                break

            try:
                events = await asyncio.to_thread(_fetch_events, conn, since)
            except Exception:
                # DB hiccup — keep the stream alive, try again next poll.
                await asyncio.sleep(_POLL_INTERVAL)
                continue

            for event in events:
                yield f"data: {json.dumps(event)}\n\n"
                # Advance the cursor past this event's timestamp.
                since = max(since, datetime.fromisoformat(event["time"]))

            # Heartbeat comment every poll interval keeps the connection alive
            # through nginx and browser idle timeouts.
            yield ": heartbeat\n\n"
            await asyncio.sleep(_POLL_INTERVAL)

    finally:
        put_conn(conn)


@router.get("")
async def live_stream(request: Request):
    """
    Server-Sent Events feed.  Connect with EventSource('/api/stream').

    Each message is a JSON object with a "type" field identifying the event
    category.  The stream never ends; the client should reconnect on disconnect.
    """
    return StreamingResponse(
        _event_generator(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control":  "no-cache",
            "X-Accel-Buffering": "no",   # nginx hint to disable buffering
        },
    )
