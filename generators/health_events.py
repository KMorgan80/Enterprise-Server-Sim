# generators/health_events.py
"""
Derives service health status-change events from a server metrics batch.

Only emits a row when a server's status actually transitions — consecutive
readings in the same state produce no output.  The caller (main.py) passes
server_states through on every call so transitions are tracked across ticks.

State machine:
  healthy  → warning   emit "warning"
  healthy  → critical  emit "critical"
  warning  → critical  emit "critical"
  critical → warning   emit "warning"
  warning  → healthy   emit "recovered"  (stored as "recovered")
  critical → healthy   emit "recovered"  (stored as "recovered")
  recovered→ healthy   emit "healthy"    (one tick after recovery normalises)
  *        → warning   emit "warning"
  *        → critical  emit "critical"

The "recovered" intermediate state exists so the dashboard can distinguish
"just came back" from a server that was never degraded.
"""
from config import UTILIZATION_WARNING_THRESHOLD, UTILIZATION_CRITICAL_THRESHOLD

# Network thresholds are in Mbps, not percent, so they live here separately.
_NETWORK_WARNING_MBPS  = 200.0
_NETWORK_CRITICAL_MBPS = 350.0


def generate(server_metrics_batch: list, server_states: dict) -> tuple[list, dict]:
    """
    Args:
        server_metrics_batch: output of server_metrics.generate() — list of
            (time, server_id, cpu, memory, disk, network, is_degraded) tuples.
        server_states: dict  server_id -> last emitted status string.
            Pass {} on the first call; always pass the returned updated_states
            on subsequent calls.

    Returns:
        (events, updated_states)
        events:         list of (time, server_id, status, triggered_by) tuples
        updated_states: updated copy of server_states for the next call
    """
    worst = _worst_per_server(server_metrics_batch)

    events        = []
    updated_states = dict(server_states)

    for server_id, vals in worst.items():
        new_status, triggered_by = _evaluate(vals)
        prev_status = server_states.get(server_id, "healthy")

        if new_status == prev_status:
            continue

        # Transitioning from degraded back to healthy emits "recovered" first.
        # On the *next* metrics tick, if still healthy, we emit "healthy".
        # This gives the dashboard a clear "just recovered" signal without
        # leaving the server permanently stuck at "recovered" (bug fix: we store
        # the emitted status, not new_status, so the recovered→healthy transition
        # fires one tick later).
        if new_status == "healthy" and prev_status in ("warning", "critical"):
            emit_status = "recovered"
        else:
            emit_status = new_status

        events.append((vals["time"], server_id, emit_status, triggered_by))
        updated_states[server_id] = emit_status   # store what was emitted, not new_status

    return events, updated_states


def _worst_per_server(batch: list) -> dict:
    """
    Collapse all readings for each server in the batch down to the worst
    observed value per metric.  In normal operation there is only one reading
    per server per metrics tick, but this handles edge cases gracefully.
    """
    worst: dict = {}
    for (t, server_id, cpu, memory, disk, network, _) in batch:
        if server_id not in worst:
            worst[server_id] = {"time": t, "cpu": cpu, "memory": memory, "disk": disk, "network": network}
        else:
            w = worst[server_id]
            w["cpu"]     = max(w["cpu"],     cpu)
            w["memory"]  = max(w["memory"],  memory)
            w["disk"]    = max(w["disk"],    disk)
            w["network"] = max(w["network"], network)
    return worst


def _evaluate(vals: dict) -> tuple[str, str | None]:
    """
    Determine the overall health status for a single server's worst readings.

    Critical overrides warning.  The first metric to breach a threshold becomes
    triggered_by; within each severity level the first (CPU → memory → disk →
    network) wins.

    Returns (status, triggered_by).
    """
    checks = [
        ("cpu",     vals["cpu"],     UTILIZATION_WARNING_THRESHOLD,  UTILIZATION_CRITICAL_THRESHOLD),
        ("memory",  vals["memory"],  UTILIZATION_WARNING_THRESHOLD,  UTILIZATION_CRITICAL_THRESHOLD),
        ("disk",    vals["disk"],    UTILIZATION_WARNING_THRESHOLD,  UTILIZATION_CRITICAL_THRESHOLD),
        ("network", vals["network"], _NETWORK_WARNING_MBPS,          _NETWORK_CRITICAL_MBPS),
    ]

    status       = "healthy"
    triggered_by = None

    for metric, value, warn, crit in checks:
        if value >= crit:
            if status != "critical":
                status       = "critical"
                triggered_by = metric
        elif value >= warn and status == "healthy":
            status       = "warning"
            triggered_by = metric

    return status, triggered_by
