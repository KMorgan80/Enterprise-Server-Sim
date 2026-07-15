# utils/topology.py
"""
In-memory server dependency graph for the simulation.

Mirrors the data in the server_dependencies table (seeded by seed.py).
Keeping a hardcoded copy here lets generators do fast dict lookups without
hitting the database on every metrics tick.

UPSTREAMS:   upstream_name → frozenset of downstream names it serves
DOWNSTREAMS: downstream_name → frozenset of upstream names it depends on

Cascading failure rule (used by gateway_metrics.generate):
    For server X, check DOWNSTREAMS[X.name].  If any of those upstreams are
    in "critical" state (from server_states), X gets degraded error/latency.
"""

# upstream_server_name → set of downstream server names it provides service to
UPSTREAMS: dict[str, frozenset[str]] = {
    "db-primary": frozenset({
        "web-server-01", "web-server-02", "web-server-03",
        "auth-service-01", "auth-service-02",
        "worker-01", "worker-02",
    }),
    "cache-server-01": frozenset({
        "web-server-01", "web-server-02", "web-server-03",
    }),
    "auth-service-01": frozenset({
        "web-server-01", "web-server-02", "web-server-03",
    }),
}

# Derived inverse: downstream_name → set of upstream names it depends on.
# Built automatically — do not edit manually.
DOWNSTREAMS: dict[str, frozenset[str]] = {}
_tmp: dict[str, set[str]] = {}
for _up, _deps in UPSTREAMS.items():
    for _dep in _deps:
        _tmp.setdefault(_dep, set()).add(_up)
for _name, _ups in _tmp.items():
    DOWNSTREAMS[_name] = frozenset(_ups)
del _tmp, _up, _deps, _dep, _name, _ups
