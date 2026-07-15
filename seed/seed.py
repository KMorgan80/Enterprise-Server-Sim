# seed/seed.py
"""
One-time database seeding for the simulation.

All seed functions are idempotent — they check the row count first and skip
if the table already has data.  Run order matters because of foreign keys:
  tenants → servers → users → developers → user_locations
  → server_dependencies → scenarios

Run directly:  python -m seed.seed
Or via the Docker entrypoint before starting the simulator.
"""
import json
import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.connection import get_connection, execute_many
from config import SERVER_COUNT, USER_COUNT, DEVELOPER_COUNT, TENANT_COUNT

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ─── Static Data ──────────────────────────────────────────────────────────────

# Five tenant organisations.  Plan tiers: "free", "pro", "enterprise".
TENANTS: list[tuple[str, str]] = [
    ("Acme Corp",        "enterprise"),
    ("Globex Inc",       "pro"),
    ("Initech",          "pro"),
    ("Umbrella Ltd",     "free"),
    ("Wayne Industries", "enterprise"),
]

# Maps each user department to its owning tenant.
# Engineering and Finance share Acme Corp (large enterprise client).
_DEPT_TO_TENANT: dict[str, str] = {
    "Engineering": "Acme Corp",
    "Finance":     "Acme Corp",
    "HR":          "Globex Inc",
    "Marketing":   "Initech",
    "Operations":  "Umbrella Ltd",
    "Sales":       "Wayne Industries",
}

SERVERS = [
    # Production — Web
    ("web-server-01",   "web",      "production"),
    ("web-server-02",   "web",      "production"),
    ("web-server-03",   "web",      "production"),
    # Production — Auth
    ("auth-service-01", "auth",     "production"),
    ("auth-service-02", "auth",     "production"),
    # Production — Database
    ("db-primary",      "database", "production"),
    ("db-replica-01",   "database", "production"),
    ("db-replica-02",   "database", "production"),
    # Production — Cache
    ("cache-server-01", "cache",    "production"),
    ("cache-server-02", "cache",    "production"),
    # Production — Workers
    ("worker-01",       "worker",   "production"),
    ("worker-02",       "worker",   "production"),
    # Staging
    ("web-staging",     "web",      "staging"),
    ("auth-staging",    "auth",     "staging"),
    ("db-staging",      "database", "staging"),
]

# (upstream_name, downstream_name) pairs that mirror utils/topology.py.
# upstream provides a service that downstream depends on.
_SERVER_DEPENDENCIES: list[tuple[str, str]] = [
    # db-primary is the source of truth for all application servers
    ("db-primary", "web-server-01"),
    ("db-primary", "web-server-02"),
    ("db-primary", "web-server-03"),
    ("db-primary", "auth-service-01"),
    ("db-primary", "auth-service-02"),
    ("db-primary", "worker-01"),
    ("db-primary", "worker-02"),
    # cache-server-01 fronts all web servers
    ("cache-server-01", "web-server-01"),
    ("cache-server-01", "web-server-02"),
    ("cache-server-01", "web-server-03"),
    # auth-service-01 gates web server access
    ("auth-service-01", "web-server-01"),
    ("auth-service-01", "web-server-02"),
    ("auth-service-01", "web-server-03"),
]

USERS = [
    # Engineering (12) — Acme Corp
    ("jsmith",    "j.smith@company.com",    "Engineering"),
    ("alopez",    "a.lopez@company.com",    "Engineering"),
    ("mchen",     "m.chen@company.com",     "Engineering"),
    ("nwilliams", "n.williams@company.com", "Engineering"),
    ("rkim",      "r.kim@company.com",      "Engineering"),
    ("bpatel",    "b.patel@company.com",    "Engineering"),
    ("ttran",     "t.tran@company.com",     "Engineering"),
    ("qwalker",   "q.walker@company.com",   "Engineering"),
    ("sohara",    "s.ohara@company.com",    "Engineering"),
    ("aferreira", "a.ferreira@company.com", "Engineering"),
    ("ilee",      "i.lee@company.com",      "Engineering"),
    ("zmartin",   "z.martin@company.com",   "Engineering"),
    # HR (6) — Globex Inc
    ("kpatel",    "k.patel@company.com",    "HR"),
    ("mmurphy",   "m.murphy@company.com",   "HR"),
    ("jrodriguez","j.rodriguez@company.com","HR"),
    ("dwhite",    "d.white@company.com",    "HR"),
    ("amorgan",   "a.morgan@company.com",   "HR"),
    ("cflores",   "c.flores@company.com",   "HR"),
    # Finance (8) — Acme Corp
    ("tbrown",    "t.brown@company.com",    "Finance"),
    ("ljohnson",  "l.johnson@company.com",  "Finance"),
    ("dgarcia",   "d.garcia@company.com",   "Finance"),
    ("hlee",      "h.lee@company.com",      "Finance"),
    ("ychan",     "y.chan@company.com",      "Finance"),
    ("pnguyen",   "p.nguyen@company.com",   "Finance"),
    ("mthompson", "m.thompson@company.com", "Finance"),
    ("oreyes",    "o.reyes@company.com",    "Finance"),
    # Marketing (8) — Initech
    ("smoore",    "s.moore@company.com",    "Marketing"),
    ("htaylor",   "h.taylor@company.com",   "Marketing"),
    ("cmartinez", "c.martinez@company.com", "Marketing"),
    ("bcooper",   "b.cooper@company.com",   "Marketing"),
    ("lperez",    "l.perez@company.com",    "Marketing"),
    ("kbaker",    "k.baker@company.com",    "Marketing"),
    ("rbell",     "r.bell@company.com",     "Marketing"),
    ("jcampbell", "j.campbell@company.com", "Marketing"),
    # Operations (8) — Umbrella Ltd
    ("bwilson",   "b.wilson@company.com",   "Operations"),
    ("panderson", "p.anderson@company.com", "Operations"),
    ("nthomas",   "n.thomas@company.com",   "Operations"),
    ("fmiller",   "f.miller@company.com",   "Operations"),
    ("srobinson", "s.robinson@company.com", "Operations"),
    ("aturner",   "a.turner@company.com",   "Operations"),
    ("wscott",    "w.scott@company.com",    "Operations"),
    ("egreen",    "e.green@company.com",    "Operations"),
    # Sales (8) — Wayne Industries
    ("ojackson",  "o.jackson@company.com",  "Sales"),
    ("fwhite",    "f.white@company.com",    "Sales"),
    ("eharris",   "e.harris@company.com",   "Sales"),
    ("mcarter",   "m.carter@company.com",   "Sales"),
    ("aevans",    "a.evans@company.com",    "Sales"),
    ("rphillips", "r.phillips@company.com", "Sales"),
    ("dwood",     "d.wood@company.com",     "Sales"),
    ("cdiaz",     "c.diaz@company.com",     "Sales"),
]

DEVELOPERS = [
    # Backend (5)
    ("Alex Rivera",   "arivera",   "backend"),
    ("Sam Nguyen",    "snguyen",   "backend"),
    ("Jordan Kim",    "jkim",      "backend"),
    ("Priya Sharma",  "psharma",   "backend"),
    ("Marcus Webb",   "mwebb",     "backend"),
    # Frontend (5)
    ("Taylor Brooks", "tbrooks",   "frontend"),
    ("Morgan Ellis",  "mellis",    "frontend"),
    ("Casey Walsh",   "cwalsh",    "frontend"),
    ("Dana Foster",   "dfoster",   "frontend"),
    ("Ryan Park",     "rpark",     "frontend"),
    # DevOps (5)
    ("Riley Pham",    "rpham",     "devops"),
    ("Drew Santos",   "dsantos",   "devops"),
    ("Jamie Chen",    "jchen",     "devops"),
    ("Lee Morrison",  "lmorrison", "devops"),
    ("Avery Thomas",  "athomas",   "devops"),
]

# (user_index, ip_address, region, city, is_primary)
# Every even-indexed user gets a secondary home IP as well.
USER_LOCATIONS = [
    # Engineering — Austin TX / Seattle WA / San Francisco CA
    (0,  "10.1.1.1",  "Texas, US",       "Austin",          True),
    (0,  "172.16.1.1","Texas, US",        "Austin",          False),
    (1,  "10.1.2.1",  "Washington, US",  "Seattle",         True),
    (2,  "10.1.3.1",  "California, US",  "San Francisco",   True),
    (2,  "172.16.1.2","California, US",  "Oakland",         False),
    (3,  "10.1.1.2",  "Texas, US",       "Austin",          True),
    (4,  "10.1.2.2",  "Washington, US",  "Seattle",         True),
    (4,  "172.16.1.3","Washington, US",  "Bellevue",        False),
    (5,  "10.1.3.2",  "California, US",  "San Francisco",   True),
    (6,  "10.1.1.3",  "Texas, US",       "Austin",          True),
    (6,  "172.16.1.4","Texas, US",       "Cedar Park",      False),
    (7,  "10.1.2.3",  "Washington, US",  "Seattle",         True),
    (8,  "10.1.3.3",  "California, US",  "San Jose",        True),
    (8,  "172.16.1.5","California, US",  "San Francisco",   False),
    (9,  "10.1.1.4",  "Texas, US",       "Austin",          True),
    (10, "10.1.2.4",  "Washington, US",  "Seattle",         True),
    (10, "172.16.1.6","Washington, US",  "Redmond",         False),
    (11, "10.1.3.4",  "California, US",  "San Francisco",   True),
    # HR — Chicago IL / Atlanta GA
    (12, "10.2.1.1",  "Illinois, US",    "Chicago",         True),
    (12, "172.16.2.1","Illinois, US",    "Evanston",        False),
    (13, "10.2.2.1",  "Georgia, US",     "Atlanta",         True),
    (14, "10.2.1.2",  "Illinois, US",    "Chicago",         True),
    (14, "172.16.2.2","Illinois, US",    "Naperville",      False),
    (15, "10.2.2.2",  "Georgia, US",     "Atlanta",         True),
    (16, "10.2.1.3",  "Illinois, US",    "Chicago",         True),
    (16, "172.16.2.3","Illinois, US",    "Oak Park",        False),
    (17, "10.2.2.3",  "Georgia, US",     "Atlanta",         True),
    # Finance — New York NY / Boston MA
    (18, "10.3.1.1",  "New York, US",    "New York City",   True),
    (18, "172.16.3.1","New Jersey, US",  "Jersey City",     False),
    (19, "10.3.2.1",  "Massachusetts, US","Boston",         True),
    (20, "10.3.1.2",  "New York, US",    "New York City",   True),
    (20, "172.16.3.2","New York, US",    "Brooklyn",        False),
    (21, "10.3.2.2",  "Massachusetts, US","Boston",         True),
    (22, "10.3.1.3",  "New York, US",    "New York City",   True),
    (22, "172.16.3.3","New York, US",    "Queens",          False),
    (23, "10.3.2.3",  "Massachusetts, US","Cambridge",      True),
    (24, "10.3.1.4",  "New York, US",    "New York City",   True),
    (24, "172.16.3.4","Connecticut, US", "Stamford",        False),
    (25, "10.3.2.4",  "Massachusetts, US","Boston",         True),
    # Marketing — Los Angeles CA / Miami FL
    (26, "10.4.1.1",  "California, US",  "Los Angeles",     True),
    (26, "172.16.4.1","California, US",  "Santa Monica",    False),
    (27, "10.4.2.1",  "Florida, US",     "Miami",           True),
    (28, "10.4.1.2",  "California, US",  "Los Angeles",     True),
    (28, "172.16.4.2","California, US",  "Burbank",         False),
    (29, "10.4.2.2",  "Florida, US",     "Miami",           True),
    (30, "10.4.1.3",  "California, US",  "Los Angeles",     True),
    (30, "172.16.4.3","California, US",  "Pasadena",        False),
    (31, "10.4.2.3",  "Florida, US",     "Fort Lauderdale", True),
    (32, "10.4.1.4",  "California, US",  "San Diego",       True),
    (32, "172.16.4.4","California, US",  "Los Angeles",     False),
    (33, "10.4.2.4",  "Florida, US",     "Orlando",         True),
    # Operations — Denver CO / Phoenix AZ
    (34, "10.5.1.1",  "Colorado, US",    "Denver",          True),
    (34, "172.16.5.1","Colorado, US",    "Boulder",         False),
    (35, "10.5.2.1",  "Arizona, US",     "Phoenix",         True),
    (36, "10.5.1.2",  "Colorado, US",    "Denver",          True),
    (36, "172.16.5.2","Colorado, US",    "Aurora",          False),
    (37, "10.5.2.2",  "Arizona, US",     "Scottsdale",      True),
    (38, "10.5.1.3",  "Colorado, US",    "Denver",          True),
    (38, "172.16.5.3","Colorado, US",    "Lakewood",        False),
    (39, "10.5.2.3",  "Arizona, US",     "Tempe",           True),
    (40, "10.5.1.4",  "Colorado, US",    "Colorado Springs",True),
    (40, "172.16.5.4","Colorado, US",    "Denver",          False),
    (41, "10.5.2.4",  "Arizona, US",     "Mesa",            True),
    # Sales — Dallas TX / Charlotte NC
    (42, "10.6.1.1",  "Texas, US",       "Dallas",          True),
    (42, "172.16.6.1","Texas, US",       "Plano",           False),
    (43, "10.6.2.1",  "North Carolina, US","Charlotte",     True),
    (44, "10.6.1.2",  "Texas, US",       "Dallas",          True),
    (44, "172.16.6.2","Texas, US",       "Fort Worth",      False),
    (45, "10.6.2.2",  "North Carolina, US","Raleigh",       True),
    (46, "10.6.1.3",  "Texas, US",       "Dallas",          True),
    (46, "172.16.6.3","Texas, US",       "Irving",          False),
    (47, "10.6.2.3",  "North Carolina, US","Charlotte",     True),
    (48, "10.6.1.4",  "Texas, US",       "Houston",         True),
    (48, "172.16.6.4","Texas, US",       "Dallas",          False),
    (49, "10.6.2.4",  "North Carolina, US","Greensboro",    True),
]

# Predefined named scenarios that inject heightened anomaly conditions.
# config_overrides: keys must match ANOMALY_RATES keys in config.py.
# duration_ticks: how many simulation ticks the scenario runs before auto-completing.
SCENARIOS: list[dict] = [
    {
        "name":             "ddos_attack",
        "display_name":     "DDoS Attack",
        "description":      (
            "Simulates a sustained distributed denial-of-service attack. "
            "Dramatically elevates brute-force login attempts and server "
            "resource pressure across all web-facing services."
        ),
        "duration_ticks":   150,
        "config_overrides": {
            "suspicious_login_chance":  0.15,
            "brute_force_chance":       0.03,
            "high_utilization_chance":  0.25,
        },
    },
    {
        "name":             "insider_threat",
        "display_name":     "Insider Threat",
        "description":      (
            "Simulates a malicious insider exfiltrating data and abusing "
            "elevated privileges. Generates bulk report exports, suspicious "
            "logins from unusual IPs, and unauthorized config changes on "
            "production databases."
        ),
        "duration_ticks":   200,
        "config_overrides": {
            "exfil_chance":                  0.025,
            "privilege_escalation_chance":   0.020,
            "suspicious_login_chance":       0.080,
        },
    },
    {
        "name":             "brute_force_campaign",
        "display_name":     "Brute Force Campaign",
        "description":      (
            "Sustained credential-stuffing campaign using both rapid burst "
            "attacks and low-and-slow password spraying to evade detection. "
            "Tests both brute-force and slow-brute-force detectors."
        ),
        "duration_ticks":   100,
        "config_overrides": {
            "brute_force_chance":       0.025,
            "slow_brute_force_chance":  0.150,
            "suspicious_login_chance":  0.100,
        },
    },
    {
        "name":             "lateral_movement",
        "display_name":     "Lateral Movement",
        "description":      (
            "An attacker with an initial foothold pivots across multiple "
            "accounts to escalate privileges. One IP probes many users while "
            "a developer account attempts unauthorized production DB access."
        ),
        "duration_ticks":   180,
        "config_overrides": {
            "lateral_movement_chance":       0.015,
            "privilege_escalation_chance":   0.012,
            "suspicious_login_chance":       0.060,
        },
    },
]


# ─── Seed Functions ───────────────────────────────────────────────────────────

def _already_seeded(conn, table: str) -> bool:
    """Return True if the table already contains at least one row."""
    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        return cur.fetchone()[0] > 0


def seed_tenants(conn) -> dict[str, int]:
    """
    Insert tenant rows and return a {name: id} mapping for use by seed_users().
    Idempotent — skips INSERT if tenants already exist and just returns ids.
    """
    if not _already_seeded(conn, "tenants"):
        execute_many(conn,
            "INSERT INTO tenants (name, plan) VALUES (%s, %s)",
            TENANTS
        )
        logger.info(f"Seeded {len(TENANTS)} tenants.")
    else:
        logger.info("Tenants already seeded, skipping.")

    with conn.cursor() as cur:
        cur.execute("SELECT name, id FROM tenants")
        return {row[0]: row[1] for row in cur.fetchall()}


def seed_servers(conn):
    if _already_seeded(conn, "servers"):
        logger.info("Servers already seeded, skipping.")
        return
    execute_many(conn,
        "INSERT INTO servers (name, service_type, environment) VALUES (%s, %s, %s)",
        SERVERS
    )
    logger.info(f"Seeded {len(SERVERS)} servers.")


def seed_users(conn, tenant_id_map: dict[str, int]):
    """
    Insert users with tenant_id resolved via _DEPT_TO_TENANT → tenant_id_map.
    Idempotent.
    """
    if _already_seeded(conn, "users"):
        logger.info("Users already seeded, skipping.")
        return

    params = [
        (username, email, dept, tenant_id_map.get(_DEPT_TO_TENANT.get(dept, ""), None))
        for username, email, dept in USERS
    ]
    execute_many(conn,
        "INSERT INTO users (username, email, department, tenant_id) VALUES (%s, %s, %s, %s)",
        params
    )
    logger.info(f"Seeded {len(USERS)} users.")


def seed_developers(conn):
    if _already_seeded(conn, "developers"):
        logger.info("Developers already seeded, skipping.")
        return
    execute_many(conn,
        "INSERT INTO developers (name, username, team) VALUES (%s, %s, %s)",
        DEVELOPERS
    )
    logger.info(f"Seeded {len(DEVELOPERS)} developers.")


def seed_user_locations(conn):
    if _already_seeded(conn, "user_known_locations"):
        logger.info("User locations already seeded, skipping.")
        return

    with conn.cursor() as cur:
        cur.execute("SELECT id FROM users ORDER BY id")
        user_ids = [row[0] for row in cur.fetchall()]

    params = [
        (user_ids[idx], ip, region, city, is_primary)
        for idx, ip, region, city, is_primary in USER_LOCATIONS
    ]
    execute_many(conn,
        "INSERT INTO user_known_locations (user_id, ip_address, region, city, is_primary) VALUES (%s, %s, %s, %s, %s)",
        params
    )
    logger.info(f"Seeded {len(params)} user locations.")


def seed_server_dependencies(conn):
    """
    Seed the server_dependencies table from the static _SERVER_DEPENDENCIES list.
    Resolves server names to IDs.  Idempotent.
    """
    if _already_seeded(conn, "server_dependencies"):
        logger.info("Server dependencies already seeded, skipping.")
        return

    with conn.cursor() as cur:
        cur.execute("SELECT name, id FROM servers")
        name_to_id = {row[0]: row[1] for row in cur.fetchall()}

    missing = set()
    params  = []
    for upstream_name, downstream_name in _SERVER_DEPENDENCIES:
        uid = name_to_id.get(upstream_name)
        did = name_to_id.get(downstream_name)
        if uid is None:
            missing.add(upstream_name)
        if did is None:
            missing.add(downstream_name)
        if uid and did:
            params.append((uid, did))

    if missing:
        logger.warning(f"Unknown server names in dependencies (skipped): {sorted(missing)}")

    execute_many(conn,
        "INSERT INTO server_dependencies (upstream_id, downstream_id) VALUES (%s, %s)",
        params
    )
    logger.info(f"Seeded {len(params)} server dependencies.")


def seed_scenarios(conn):
    """
    Insert predefined simulation scenarios.  Idempotent — uses INSERT ... ON CONFLICT DO NOTHING
    so individual scenarios can be added without re-running all.
    """
    with conn.cursor() as cur:
        for scenario in SCENARIOS:
            cur.execute("""
                INSERT INTO scenarios
                    (name, display_name, description, duration_ticks, config_overrides)
                VALUES (%s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (name) DO NOTHING
            """, (
                scenario["name"],
                scenario["display_name"],
                scenario["description"],
                scenario["duration_ticks"],
                json.dumps(scenario["config_overrides"]),
            ))
        conn.commit()
    logger.info(f"Seeded {len(SCENARIOS)} scenarios (idempotent).")


def run():
    assert len(SERVERS)    == SERVER_COUNT,    f"Expected {SERVER_COUNT} servers, got {len(SERVERS)}"
    assert len(USERS)      == USER_COUNT,      f"Expected {USER_COUNT} users, got {len(USERS)}"
    assert len(DEVELOPERS) == DEVELOPER_COUNT, f"Expected {DEVELOPER_COUNT} developers, got {len(DEVELOPERS)}"
    assert len(TENANTS)    == TENANT_COUNT,    f"Expected {TENANT_COUNT} tenants, got {len(TENANTS)}"

    conn = get_connection()
    try:
        # Order matters: tenants → servers → users (needs both) → developers
        # → user_locations (needs users) → server_dependencies (needs servers)
        # → scenarios (standalone)
        tenant_id_map = seed_tenants(conn)
        seed_servers(conn)
        seed_users(conn, tenant_id_map)
        seed_developers(conn)
        seed_user_locations(conn)
        seed_server_dependencies(conn)
        seed_scenarios(conn)
        logger.info("Seeding complete.")
    finally:
        conn.close()


if __name__ == "__main__":
    run()
