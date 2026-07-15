# generators/server_metrics.py
"""
Generates per-server resource utilisation readings for each metrics tick.

Each active server produces one reading per call.  The values are influenced
by three factors:

1. Base range  — normal operating band per metric (see _NORMAL).
2. User load   — active user count scales metrics up by an amount that varies
                 per service type (web servers feel it most; cache servers feel
                 it on memory; databases see CPU pressure).
3. Anomaly spike — ANOMALY_RATES["high_utilization_chance"] chance of randomly
                   spiking one metric into the critical range.

Disk is handled specially: instead of a random value from _NORMAL, it uses a
per-server baseline that drifts upward monotonically (passed in from main.py)
with small variance.  Developer chore events that mention purge/rotate/compress
trigger a baseline reset in main.py.

is_degraded is set True when any of cpu, memory, or disk exceeds the warning
threshold — health_events.py reads this flag to drive status transitions.
"""
import random
from config import ANOMALY_RATES, UTILIZATION_WARNING_THRESHOLD

# ── Operating ranges ──────────────────────────────────────────────────────────

# Normal healthy values (lo, hi).
_NORMAL: dict[str, tuple[float, float]] = {
    "cpu":     (10.0,  60.0),
    "memory":  (30.0,  70.0),
    "disk":    (20.0,  60.0),   # Only used as spike baseline floor; disk uses baselines dict.
    "network": ( 5.0, 120.0),
}

# Spike ranges injected when a utilisation anomaly fires.
_SPIKE: dict[str, tuple[float, float]] = {
    "cpu":     (85.0,  97.0),
    "memory":  (85.0,  97.0),
    "disk":    (85.0,  97.0),
    "network": (200.0, 450.0),
}

# ── Per-service user-load sensitivities ───────────────────────────────────────
# How much each metric rises (in percentage points) when user load goes from
# 0 → 1.0 (0 users → USER_COUNT users).  Web servers are most sensitive to
# user traffic; cache servers see memory pressure; databases see CPU and memory;
# workers feel CPU and network.
_USER_SENSITIVITY: dict[str, dict[str, float]] = {
    "web":      {"cpu": 22.0, "memory": 10.0, "network": 40.0},
    "auth":     {"cpu": 15.0, "memory":  8.0, "network": 12.0},
    "database": {"cpu": 18.0, "memory": 15.0, "network":  8.0},
    "cache":    {"cpu":  5.0, "memory": 22.0, "network": 18.0},
    "worker":   {"cpu": 12.0, "memory":  8.0, "network": 14.0},
}

# Normalisation constant: total number of users in the simulation.
_TOTAL_USERS = 50


def generate(
    servers: list,
    now,
    active_user_count: int = 0,
    disk_baselines: dict | None = None,
) -> list:
    """
    Produce one metric reading per active server.

    Args:
        servers:           list of server dicts (id, name, service_type, is_active, …)
        now:               current simulated datetime
        active_user_count: number of currently logged-in users; used to scale
                           CPU, memory, and network up proportionally.
        disk_baselines:    dict  server_id → current disk baseline percentage.
                           Updated by main.py each metrics tick (monotonic drift).
                           Falls back to 25.0 if a server is missing.

    Returns:
        List of tuples:
          (time, server_id, cpu_percent, memory_percent, disk_percent,
           network_io_mbps, is_degraded)
    """
    disk_baselines = disk_baselines or {}

    # Normalise user count to 0.0–1.0 so sensitivities are independent of
    # the total user pool size.
    user_load = min(1.0, active_user_count / _TOTAL_USERS)

    rows = []
    for server in servers:
        if not server["is_active"]:
            continue

        sens = _USER_SENSITIVITY.get(server["service_type"], {})

        # Roll whether to spike one metric this reading.
        inject_spike = random.random() < ANOMALY_RATES["high_utilization_chance"]
        spike_metric = random.choice(["cpu", "memory", "disk", "network"]) if inject_spike else None

        cpu     = _metric("cpu",  spike_metric, user_load, sens.get("cpu",     0.0))
        memory  = _metric("memory", spike_metric, user_load, sens.get("memory", 0.0))
        network = _metric("network", spike_metric, user_load, sens.get("network", 0.0))

        # Disk uses a monotonically drifting baseline rather than pure random
        # to simulate gradual log/data accumulation.  A small ±1.5% variance
        # is added on top of the baseline for realism.
        if spike_metric == "disk":
            disk = random.uniform(*_SPIKE["disk"])
        else:
            baseline = disk_baselines.get(server["id"], 25.0)
            disk = min(99.9, baseline + random.uniform(-1.5, 1.5))

        is_degraded = any(v >= UTILIZATION_WARNING_THRESHOLD for v in [cpu, memory, disk])

        rows.append((
            now,
            server["id"],
            round(cpu, 2),
            round(memory, 2),
            round(disk, 2),
            round(network, 2),
            is_degraded,
        ))

    return rows


def _metric(name: str, spike_metric: str | None, user_load: float, sensitivity: float) -> float:
    """
    Draw a single metric value, applying the user-load bonus when not spiking.

    Args:
        name:        metric name — key into _NORMAL / _SPIKE
        spike_metric: which metric (if any) is being spiked this tick
        user_load:   0.0–1.0 normalised active user fraction
        sensitivity: maximum additive bonus at user_load = 1.0

    Returns:
        Metric value clamped to [0.0, 99.9] for percentages, unclamped for network.
    """
    if name == spike_metric:
        return random.uniform(*_SPIKE[name])

    lo, hi = _NORMAL[name]
    base   = random.uniform(lo, hi)
    value  = base + user_load * sensitivity

    # Network is in Mbps and can legitimately exceed 100; percentages are capped.
    if name == "network":
        return min(999.9, value)
    return min(99.9, value)
