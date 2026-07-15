# generators/login_events.py
"""
Injects anomalous login events into the simulation stream.

Normal successful logins are handled entirely by sessions.py (they are tied
to real session rows with RETURNING ids).  This module injects five anomaly
patterns the analytics engine is designed to detect:

  suspicious_login      — successful login from a foreign IP never seen in
                          user_known_locations. (per-user per-tick)

  brute_force           — rapid burst of 8–20 failed logins against one target
                          user from a single unknown IP. (per-tick)

  lateral_movement      — one IP hits 3–5 distinct users within the same tick
                          window, simulating an attacker pivoting across accounts
                          after establishing a foothold. (per-tick)

  slow_brute_force      — 1–2 quiet failures against a random user from an
                          unknown IP.  Accumulates over 24 hours to trigger the
                          slow_brute_force detector (threshold: 15 failures/24h).
                          (per-tick, higher base rate)

  credential_stuffing   — 5–10 distinct botnet IPs each send 1–3 failures against
                          the same user within 30 minutes.  No single IP exceeds
                          burst thresholds, but the aggregate distinct-IP count
                          triggers the credential_stuffing detector. (per-tick)
"""
import random
from datetime import timedelta
from config import ANOMALY_RATES

# IPs guaranteed to never appear in any user's known_locations table.
# Used for suspicious logins, brute force, lateral movement, and slow brute force.
_UNKNOWN_IPS: list[tuple[str, str, str]] = [
    ("45.33.32.156",   "Russia",      "Moscow"),
    ("103.21.244.0",   "China",       "Beijing"),
    ("185.220.101.1",  "Germany",     "Frankfurt"),
    ("62.102.148.68",  "Ukraine",     "Kyiv"),
    ("194.165.16.11",  "Romania",     "Bucharest"),
    ("91.108.4.0",     "Netherlands", "Amsterdam"),
    ("5.188.206.14",   "Russia",      "Saint Petersburg"),
    ("185.107.80.202", "Iran",        "Tehran"),
    ("194.50.16.198",  "China",       "Shanghai"),
    ("89.248.172.16",  "Netherlands", "Dordrecht"),
]

# Larger pool of botnet node IPs used exclusively for credential stuffing.
# Each IP sends only 1–3 attempts per stuffing burst so no individual IP
# triggers the brute_force or slow_brute_force detectors.
_STUFFING_IPS: list[tuple[str, str, str]] = [
    ("185.234.218.19", "Brazil",         "São Paulo"),
    ("103.76.228.14",  "India",          "Mumbai"),
    ("46.101.127.47",  "United Kingdom", "London"),
    ("213.108.105.71", "France",         "Paris"),
    ("91.219.212.250", "Poland",         "Warsaw"),
    ("195.225.152.6",  "Turkey",         "Istanbul"),
    ("78.47.243.65",   "Germany",        "Berlin"),
    ("5.39.80.110",    "France",         "Lyon"),
    ("95.211.193.108", "Netherlands",    "Rotterdam"),
    ("158.255.78.2",   "Ukraine",        "Odessa"),
    ("216.58.215.110", "Japan",          "Tokyo"),
    ("117.18.137.2",   "South Korea",    "Seoul"),
    ("196.218.100.4",  "Egypt",          "Cairo"),
    ("41.215.250.210", "Nigeria",        "Lagos"),
    ("200.63.45.14",   "Mexico",         "Mexico City"),
]


def generate(users: list, user_locations: dict, now) -> list:
    """
    Generate anomalous login rows for the current tick.

    Args:
        users:          full list of user dicts (id, is_active, …)
        user_locations: dict  user_id -> list of known location dicts
        now:            current simulated datetime

    Returns:
        List of tuples: (time, user_id, ip_address, region, city, success, failure_reason)
    """
    rows = []
    active_users = [u for u in users if u["is_active"]]
    if not active_users:
        return rows

    # ── Suspicious login (per-user per-tick) ──────────────────────────────────
    for user in active_users:
        if random.random() < ANOMALY_RATES["suspicious_login_chance"]:
            ip, region, city = random.choice(_UNKNOWN_IPS)
            t = now - timedelta(seconds=random.randint(0, 60))
            rows.append((t, user["id"], ip, region, city, True, None))

    # ── Brute force burst (per-tick) ──────────────────────────────────────────
    if random.random() < ANOMALY_RATES["brute_force_chance"]:
        rows.extend(_brute_force(active_users, now))

    # ── Lateral movement (per-tick) ───────────────────────────────────────────
    if random.random() < ANOMALY_RATES["lateral_movement_chance"]:
        rows.extend(_lateral_movement(active_users, now))

    # ── Slow brute force (per-tick) ───────────────────────────────────────────
    if random.random() < ANOMALY_RATES["slow_brute_force_chance"]:
        rows.extend(_slow_brute_force(active_users, now))

    # ── Credential stuffing (per-tick) ────────────────────────────────────────
    if random.random() < ANOMALY_RATES["credential_stuffing_chance"]:
        rows.extend(_credential_stuffing(active_users, now))

    return rows


def _brute_force(active_users: list, now) -> list:
    """
    Rapid burst: 8–20 failed logins against one user from a single unknown IP,
    spaced ~3 seconds apart.  Detectable by brute_force detector (≥5 in N min).
    """
    target               = random.choice(active_users)
    attacker_ip, region, city = random.choice(_UNKNOWN_IPS)
    count                = random.randint(8, 20)
    return [
        (now - timedelta(seconds=(count - i) * 3),
         target["id"], attacker_ip, region, city, False, "bad_password")
        for i in range(count)
    ]


def _lateral_movement(active_users: list, now) -> list:
    """
    One attacker IP probes 3–5 distinct users in the same time window.
    Simulates post-compromise pivoting.  Detectable by lateral_movement detector.
    """
    sample_size               = min(len(active_users), random.randint(3, 5))
    targets                   = random.sample(active_users, sample_size)
    attacker_ip, region, city = random.choice(_UNKNOWN_IPS)
    rows = []
    for i, user in enumerate(targets):
        t       = now - timedelta(seconds=(sample_size - i) * random.randint(60, 180))
        success = random.random() < 0.25
        reason  = None if success else "bad_password"
        rows.append((t, user["id"], attacker_ip, region, city, success, reason))
    return rows


def _slow_brute_force(active_users: list, now) -> list:
    """
    Low-and-slow: 1–2 quiet failures against a single user from an unknown IP.
    Repeated each tick at base rate.  Accumulates over 24 hours to trigger the
    slow_brute_force detector (threshold: 15 failures in 24 h).
    """
    target               = random.choice(active_users)
    attacker_ip, region, city = random.choice(_UNKNOWN_IPS)
    count                = random.randint(1, 2)
    return [
        (now - timedelta(seconds=random.randint(0, 90)),
         target["id"], attacker_ip, region, city, False, "bad_password")
        for _ in range(count)
    ]


def _credential_stuffing(active_users: list, now) -> list:
    """
    Distributed attack: 5–10 distinct botnet IPs each send 1–3 failed logins
    against the same user account, spread over the last 30 minutes.

    Each individual IP stays well below the brute_force burst threshold, but
    the aggregate distinct-IP count against one user triggers the
    credential_stuffing detector (≥5 distinct unknown IPs in 1 hour).
    """
    target   = random.choice(active_users)
    ip_count = min(len(_STUFFING_IPS), random.randint(5, 10))
    ip_pool  = random.sample(_STUFFING_IPS, ip_count)
    rows     = []
    for ip, region, city in ip_pool:
        count = random.randint(1, 3)
        for _ in range(count):
            # Spread timestamps randomly over the past 30 minutes
            t = now - timedelta(seconds=random.randint(0, 1_800))
            rows.append((t, target["id"], ip, region, city, False, "bad_password"))
    return rows
