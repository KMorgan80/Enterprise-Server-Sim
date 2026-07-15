# generators/developer_events.py
"""
Generates developer activity events (commits, deployments, config changes)
for currently logged-in developers.

0–3 events are emitted per tick (weighted toward 1).  Each event is assigned
to a random active developer and a random target server.  Events are backdated
up to 30 seconds so timestamps look natural.

Two anomaly patterns are injected here:

  privilege_escalation — a developer issues a config_change targeting a
      production database server with a description that matches what the
      privilege_escalation detector looks for.  Rate controlled by
      ANOMALY_RATES["privilege_escalation_chance"].

  disk cleanup chores  — certain commit messages contain "purge", "rotate", or
      "compress".  main.py detects these keywords in de_rows and resets the
      disk baseline for the targeted server, modelling periodic log rotation
      and artifact cleanup.
"""
import random
from datetime import timedelta
from config import ANOMALY_RATES

_COMMITS: list[str] = [
    "fix: resolve null pointer in auth middleware",
    "feat: add pagination to user list endpoint",
    "refactor: clean up database query builder",
    "fix: handle edge case in session timeout",
    "chore: update dependencies",
    "feat: implement caching layer for API responses",
    "fix: correct memory leak in worker thread",
    "test: add unit tests for payment module",
    "feat: add rate limiting to public endpoints",
    "fix: resolve race condition in job scheduler",
    "refactor: extract config loading into helper",
    "feat: expose health check endpoint",
    "fix: sanitize user input in search handler",
    "chore: remove deprecated API calls",
    "feat: add structured logging to request pipeline",
    # Disk-cleanup chores — main.py watches for these keywords to reset baselines.
    "chore: purge old log files from worker nodes",
    "chore: rotate database backups and compress archives",
    "chore: compress and archive audit logs to cold storage",
    "chore: purge stale build artifacts from CI storage",
    "chore: rotate application logs and reclaim disk space",
]

_DEPLOYMENTS: list[str] = [
    "deploy: release v2.3.1 to production",
    "deploy: hotfix for authentication bypass",
    "deploy: scheduled maintenance release",
    "deploy: rollback to v2.2.9 due to stability issues",
    "deploy: canary release of new search service",
    "deploy: release v3.0.0-rc1 to staging",
]

_CONFIG_CHANGES: list[str] = [
    "config: increase connection pool size",
    "config: update rate limit thresholds",
    "config: rotate API keys",
    "config: adjust cache TTL for session tokens",
    "config: update firewall rules",
    "config: enable verbose logging on auth service",
]

# Descriptions used exclusively by the privilege escalation injector.
# These target production databases and match what privilege_escalation.py detects.
_PRIV_ESC_DESCRIPTIONS: list[str] = [
    "config: grant superuser privileges to service account on db-primary",
    "config: disable query audit logging on production database",
    "config: modify pg_hba.conf to allow remote root access",
    "config: elevate connection pool credentials on db-primary",
    "config: bypass row-level security policies on production schema",
]

# (event_type, relative_weight, message_pool)
_EVENT_TYPES: list[tuple[str, int, list[str]]] = [
    ("commit",        70, _COMMITS),
    ("deployment",    20, _DEPLOYMENTS),
    ("config_change", 10, _CONFIG_CHANGES),
]
_WEIGHTS = [e[1] for e in _EVENT_TYPES]


def generate(active_dev_sessions: dict, developers: list, servers: list, now) -> list:
    """
    Produce 0–3 developer events for the current tick, plus optional anomaly
    injections (privilege escalation).

    Only developers that are currently logged in (present in active_dev_sessions)
    can produce normal events.  Privilege escalation is injected independently.

    Args:
        active_dev_sessions: dict  dev_id -> session dict
        developers:          full list of developer dicts (id, name, team, …)
        servers:             list of server dicts (id, name, service_type, environment, …)
        now:                 current simulated datetime

    Returns:
        List of tuples: (time, developer_id, event_type, target_service, description)
    """
    rows = []

    # ── Privilege escalation injection ────────────────────────────────────────
    # Injected regardless of whether there are active devs — the attacker may
    # be operating under a compromised or background service account.
    if random.random() < ANOMALY_RATES["privilege_escalation_chance"]:
        priv_rows = _privilege_escalation(developers, servers, now)
        rows.extend(priv_rows)

    # ── Normal developer events ───────────────────────────────────────────────
    if not active_dev_sessions:
        return rows

    active_devs = [d for d in developers if d["id"] in active_dev_sessions]
    if not active_devs:
        return rows

    count = random.choices([0, 1, 2, 3], weights=[20, 50, 20, 10])[0]
    for _ in range(count):
        dev                        = random.choice(active_devs)
        event_type, _, messages    = random.choices(_EVENT_TYPES, weights=_WEIGHTS)[0]
        description                = random.choice(messages)
        target                     = random.choice(servers)["name"]
        t                          = now - timedelta(seconds=random.randint(0, 30))
        rows.append((t, dev["id"], event_type, target, description))

    return rows


def _privilege_escalation(developers: list, servers: list, now) -> list:
    """
    Inject a single config_change event targeting a production database.

    Privilege escalation descriptions are chosen from _PRIV_ESC_DESCRIPTIONS
    so the privilege_escalation detector (which queries for config_change on
    production database servers) reliably flags these events.

    If no developers exist or no production database servers are available,
    returns an empty list rather than raising.
    """
    if not developers:
        return []
    db_prod_servers = [
        s for s in servers
        if s.get("service_type") == "database" and s.get("environment") == "production"
    ]
    if not db_prod_servers:
        return []

    dev    = random.choice(developers)
    target = random.choice(db_prod_servers)
    desc   = random.choice(_PRIV_ESC_DESCRIPTIONS)
    t      = now - timedelta(seconds=random.randint(0, 30))
    return [(t, dev["id"], "config_change", target["name"], desc)]
