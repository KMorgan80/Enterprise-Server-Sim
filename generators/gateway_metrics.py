# generators/gateway_metrics.py
"""
Generates API gateway / load-balancer metrics for web and auth servers.

Only web and auth service types produce gateway metrics — database, cache, and
worker servers are backend services with no public-facing request traffic.

Three load states are possible per reading:

  normal      (96% of ticks) — healthy traffic, low error rate, good latency.
  high_load   ( 4% of ticks) — elevated RPS, higher errors, higher latency.
  cascade     (when any upstream is critical) — degraded RPS, high error rate,
              severe latency.  Determined via the DOWNSTREAMS topology map.

CPU → latency coupling:
  When a server's CPU exceeds 70 %, each additional percent of CPU adds
  proportional latency (up to +500 ms at 100 % CPU).  This creates a visible
  correlation between server_metrics spikes and gateway_metrics latency on the
  dashboard.
"""
import random
from utils.topology import DOWNSTREAMS

# ── Load-state metric ranges ──────────────────────────────────────────────────

_NORMAL: dict[str, tuple[float, float]] = {
    "rps":     (  50.0,  400.0),
    "error":   (   0.1,    2.0),
    "latency": (  40.0,  200.0),
}

_HIGH_LOAD: dict[str, tuple[float, float]] = {
    "rps":     ( 400.0, 1200.0),
    "error":   (  10.0,   35.0),
    "latency": ( 500.0, 2000.0),
}

# Cascading failure: upstream is critical, so this downstream is degraded.
_CASCADE: dict[str, tuple[float, float]] = {
    "rps":     ( 100.0,  500.0),   # Traffic can still arrive but is partially dropping
    "error":   (  20.0,   55.0),   # High error rate due to upstream unavailability
    "latency": ( 800.0, 4000.0),   # Severe timeouts waiting for upstream
}

_HIGH_LOAD_CHANCE = 0.04
_GATEWAY_TYPES    = {"web", "auth"}

# CPU threshold above which extra latency is added (percentage points).
_CPU_LATENCY_THRESHOLD = 70.0
# Maximum extra latency (ms) added at 100 % CPU.
_CPU_LATENCY_MAX_BONUS = 500.0


def generate(
    servers: list,
    now,
    cpu_map: dict | None = None,
    server_name_states: dict | None = None,
) -> list:
    """
    Produce one gateway reading per active web/auth server.

    Args:
        servers:            list of server dicts (id, name, service_type, is_active, …)
        now:                current simulated datetime
        cpu_map:            dict  server_id → cpu_percent from the same metrics tick.
                            Used to add CPU-proportional latency.  Defaults to 50 %
                            if a server is not in the map.
        server_name_states: dict  server_name → health status string
                            ("healthy", "warning", "critical", "recovered").
                            Used to detect upstream failures via DOWNSTREAMS.

    Returns:
        List of tuples: (time, server_id, requests_per_sec, error_rate, latency_ms)
    """
    cpu_map            = cpu_map or {}
    server_name_states = server_name_states or {}

    rows = []
    for server in servers:
        if not server["is_active"] or server["service_type"] not in _GATEWAY_TYPES:
            continue

        # ── Determine load state ──────────────────────────────────────────────
        # Check whether any upstream dependency is currently critical.
        upstream_names = DOWNSTREAMS.get(server["name"], frozenset())
        is_cascade     = any(
            server_name_states.get(up_name) == "critical"
            for up_name in upstream_names
        )

        if is_cascade:
            pool = _CASCADE
        elif random.random() < _HIGH_LOAD_CHANCE:
            pool = _HIGH_LOAD
        else:
            pool = _NORMAL

        rps   = random.uniform(*pool["rps"])
        error = random.uniform(*pool["error"])

        # ── CPU → latency coupling ────────────────────────────────────────────
        # Base latency comes from the load-state pool.  If the server's own CPU
        # is high, we add proportional extra latency to model thread contention
        # and garbage collection pauses at high utilisation.
        base_latency = random.uniform(*pool["latency"])
        cpu          = cpu_map.get(server["id"], 50.0)
        if cpu > _CPU_LATENCY_THRESHOLD:
            bonus = ((cpu - _CPU_LATENCY_THRESHOLD) / (100.0 - _CPU_LATENCY_THRESHOLD)) * _CPU_LATENCY_MAX_BONUS
        else:
            bonus = 0.0
        latency = base_latency + bonus

        rows.append((now, server["id"], round(rps, 2), round(error, 2), round(latency, 2)))

    return rows
