# generators/sessions.py
"""
Per-tick session lifecycle management for users and developers.

This is the only generator that makes direct DB calls because we need the
RETURNING id from each INSERT to link subsequent user_events rows back to
their parent session.  Every other generator is a pure function.

Login and logout probabilities are modulated by a circadian + day-of-week
factor (utils.time_patterns.combined_factor) so activity naturally peaks
during business hours and falls off overnight and on weekends.  The effective
steady-state active fractions vary with sim time:

  Business-hours peak:  users ≈ 50–60 % active,  devs ≈ 65–75 %
  Off-peak / overnight: users ≈  5–15 % active,  devs ≈ 10–25 %

Each new session dict includes a "last_event_at" timestamp so
generators/user_events.py can apply a session-momentum decay factor.
"""
import random
from config import (
    USER_LOGIN_CHANCE_PER_TICK, USER_LOGOUT_CHANCE_PER_TICK,
    DEV_LOGIN_CHANCE_PER_TICK,  DEV_LOGOUT_CHANCE_PER_TICK,
)
from db.connection import execute_returning, execute_query
from utils.time_patterns import combined_factor

_INSERT_USER_SESSION = """
    INSERT INTO user_sessions (user_id, login_time, ip_address, region, city)
    VALUES (%s, %s, %s, %s, %s) RETURNING id
"""
_CLOSE_USER_SESSION = "UPDATE user_sessions SET logout_time = %s WHERE id = %s"

_INSERT_DEV_SESSION = """
    INSERT INTO developer_sessions (developer_id, login_time)
    VALUES (%s, %s) RETURNING id
"""
_CLOSE_DEV_SESSION = "UPDATE developer_sessions SET logout_time = %s WHERE id = %s"


def tick(active_user_sessions, active_dev_sessions, users, developers, user_locations, conn, now):
    """
    Process one simulation tick of session churn.

    Inactive entities roll against their login chance (scaled by combined_factor);
    active ones roll against their logout chance (inversely scaled so people are
    less likely to disconnect during peak hours).  Users without a known location
    are never logged in — the login is always attributed to a real IP from
    user_known_locations.

    Args:
        active_user_sessions: dict  user_id  -> {session_id, ip_address, region, city, last_event_at}
        active_dev_sessions:  dict  dev_id   -> {session_id}
        users:                list of user dicts (id, department, is_active, …)
        developers:           list of developer dicts (id, …)
        user_locations:       dict  user_id -> list of location dicts
        conn:                 live psycopg2 connection
        now:                  current simulated datetime (timezone-aware UTC)

    Returns:
        (updated_user_sessions, updated_dev_sessions, login_event_rows)
        login_event_rows is a list of tuples ready for bulk insert into login_events.
    """
    hour    = now.hour
    weekday = now.weekday()

    # Build a quick lookup so we can find department during logout checks.
    user_map = {u["id"]: u for u in users}

    new_user_sessions = dict(active_user_sessions)
    new_dev_sessions  = dict(active_dev_sessions)
    login_rows = []

    # ── User logins ────────────────────────────────────────────────────────────
    for user in users:
        if not user["is_active"] or user["id"] in new_user_sessions:
            continue

        # Scale login chance by circadian + weekday factor for the user's dept.
        dept   = user.get("department")
        factor = combined_factor(hour, weekday, department=dept)
        if random.random() >= USER_LOGIN_CHANCE_PER_TICK * factor:
            continue

        locs = user_locations.get(user["id"], [])
        if not locs:
            # No known locations seeded for this user — skip silently.
            continue
        loc = random.choice(locs)
        session_id = execute_returning(conn, _INSERT_USER_SESSION, (
            user["id"], now, loc["ip_address"], loc["region"], loc["city"]
        ))
        new_user_sessions[user["id"]] = {
            "session_id":    session_id,
            "ip_address":    loc["ip_address"],
            "region":        loc["region"],
            "city":          loc["city"],
            "last_event_at": now,   # momentum baseline — updated by user_events.generate()
        }
        login_rows.append((now, user["id"], loc["ip_address"], loc["region"], loc["city"], True, None))

    # ── User logouts ───────────────────────────────────────────────────────────
    # Logout chance is inversely scaled: at combined_factor=1.0 the chance equals
    # base; at combined_factor=0.05 (e.g., 3am Sunday) it rises to ~1.95× base
    # so off-hours sessions drain naturally.
    to_logout = []
    for uid, sess in new_user_sessions.items():
        u      = user_map.get(uid, {})
        dept   = u.get("department")
        factor = combined_factor(hour, weekday, department=dept)
        effective_logout = USER_LOGOUT_CHANCE_PER_TICK * (2.0 - factor)
        if random.random() < effective_logout:
            to_logout.append((uid, sess))

    for uid, sess in to_logout:
        execute_query(conn, _CLOSE_USER_SESSION, (now, sess["session_id"]))
        del new_user_sessions[uid]

    # ── Dev logins ─────────────────────────────────────────────────────────────
    dev_factor = combined_factor(hour, weekday, is_developer=True)
    for dev in developers:
        if dev["id"] in new_dev_sessions:
            continue
        if random.random() >= DEV_LOGIN_CHANCE_PER_TICK * dev_factor:
            continue
        session_id = execute_returning(conn, _INSERT_DEV_SESSION, (dev["id"], now))
        new_dev_sessions[dev["id"]] = {"session_id": session_id}

    # ── Dev logouts ────────────────────────────────────────────────────────────
    dev_logout_effective = DEV_LOGOUT_CHANCE_PER_TICK * (2.0 - dev_factor)
    dev_to_logout = [
        (did, sess) for did, sess in new_dev_sessions.items()
        if random.random() < dev_logout_effective
    ]
    for did, sess in dev_to_logout:
        execute_query(conn, _CLOSE_DEV_SESSION, (now, sess["session_id"]))
        del new_dev_sessions[did]

    return new_user_sessions, new_dev_sessions, login_rows
