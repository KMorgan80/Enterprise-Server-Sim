# config.py
"""
Static startup configuration for the simulator.

Most values here can be overridden at runtime via the sim_control table
(modified through the Config dashboard page).  The simulator polls that table
every 10 ticks and hot-reloads what it can.

ANOMALY_RATES is a mutable dict — main.py updates it in-place when a scenario
is active so all generators automatically pick up the overrides without
requiring signature changes.

Runtime-hot-reloadable (via sim_control or active scenario):
  speed, offset_hours            → sim_clock.update()
  generation                     → session state reset
  All keys in ANOMALY_RATES      → read on every inject call
  inactivity_threshold_hours     → inactivity detector reads from DB each pass
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ─── Database ─────────────────────────────────────────────────────────────────
DB_CONFIG = {
    "dbname":   os.getenv("POSTGRES_DB"),
    "user":     os.getenv("POSTGRES_USER"),
    "password": os.getenv("POSTGRES_PASSWORD"),
    "host":     os.getenv("POSTGRES_HOST"),
    "port":     os.getenv("POSTGRES_PORT"),
}

# ─── Anomaly Injection Rates ──────────────────────────────────────────────────
# This dict is mutated in-place by main.py when sim_control or a scenario
# overrides a rate.  Generators import it as a reference — mutations are visible.
ANOMALY_RATES = {
    "suspicious_login_chance":      0.02,   # Per active user per tick
    "brute_force_chance":           0.005,  # Per tick (burst of 8-20 failures, one user)
    "high_utilization_chance":      0.05,   # Per server per metrics tick
    "exfil_chance":                 0.002,  # Per active session per tick (burst of exports)
    "privilege_escalation_chance":  0.003,  # Per tick (dev targets production DB)
    "lateral_movement_chance":      0.002,  # Per tick (one IP hits multiple users)
    "slow_brute_force_chance":      0.03,   # Per tick (1-2 quiet failures, accumulates)
    "credential_stuffing_chance":   0.002,  # Per tick (5-10 distinct IPs, one user)
}

# ─── Entity Counts ────────────────────────────────────────────────────────────
SERVER_COUNT    = 15
USER_COUNT      = 50
DEVELOPER_COUNT = 15
TENANT_COUNT    = 5

# ─── Simulation Streaming ─────────────────────────────────────────────────────
STREAM_TICK_SECONDS   = 2    # Real seconds between ticks
METRICS_TICK_INTERVAL = 5    # Emit server/gateway metrics every N ticks

# ─── Simulation Clock ─────────────────────────────────────────────────────────
SIM_TIME_OFFSET_HOURS = 0
SIM_TIME_DAY_OFFSET   = 0   # whole days added to sim start (0 = real calendar day)
SIM_TIME_SPEED        = 1.0

# ─── Session Behaviour ────────────────────────────────────────────────────────
USER_LOGIN_CHANCE_PER_TICK   = 0.03
USER_LOGOUT_CHANCE_PER_TICK  = 0.04
DEV_LOGIN_CHANCE_PER_TICK    = 0.04
DEV_LOGOUT_CHANCE_PER_TICK   = 0.025

# ─── Utilisation Thresholds ───────────────────────────────────────────────────
UTILIZATION_WARNING_THRESHOLD  = 75.0
UTILIZATION_CRITICAL_THRESHOLD = 90.0

# ─── Anomaly Detection ────────────────────────────────────────────────────────
INACTIVITY_THRESHOLD_HOURS = 8
