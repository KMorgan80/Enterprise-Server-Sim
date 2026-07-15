# generators/user_events.py
"""
Generates realistic in-session activity events for logged-in users.

Two mechanisms control the probability of a user acting on any given tick:

1. Session momentum — exponential decay based on idle time.  A user who just
   acted has close to full 40 % base chance; one who has been idle for 30+
   minutes has a much lower chance (~8 %).  This models realistic "bursting"
   behaviour: people do several things in a row then go quiet.

2. Data exfiltration injection — per session per tick there is a small chance
   (ANOMALY_RATES["exfil_chance"]) of triggering a burst of 6–10 report_export
   events, simulating bulk data download by a malicious or compromised account.
   The data_exfiltration detector in analytics/ is calibrated to this pattern.

Session dicts are mutated in-place: "last_event_at" is updated whenever a user
generates a normal event so the momentum state persists across ticks.

The exfil burst does NOT update last_event_at — it is injected as a batch of
back-dated events rather than real-time activity, matching how exfil typically
shows up in logs as a burst that was just discovered.
"""
import math
import random
from datetime import timedelta
from config import ANOMALY_RATES

# ── Department-specific event pools ──────────────────────────────────────────
# Each entry is (event_type, resource_template).
# {0} is filled with a random integer 1–999.
_DEPT_EVENTS: dict[str, list[tuple[str, str]]] = {
    "Engineering": [
        ("code_review",       "PR #{}"),
        ("pull_request_view", "branch/feature-{}"),
        ("api_test",          "/api/v2/endpoint-{}"),
        ("log_view",          "service-{}/logs"),
        ("deployment_check",  "deploy/build-{}"),
        ("build_trigger",     "pipeline/job-{}"),
    ],
    "HR": [
        ("employee_record_view", "employee/{}"),
        ("timesheet_review",     "timesheet/week-{}"),
        ("onboarding_form",      "onboarding/{}"),
        ("performance_review",   "review/Q{}"),
        ("policy_view",          "policy/section-{}"),
        ("report_export",        "reports/hr-{}"),
    ],
    "Finance": [
        ("invoice_view",     "invoice/INV-{}"),
        ("expense_report",   "expense/EXP-{}"),
        ("budget_review",    "budget/dept-{}"),
        ("payment_approval", "payments/PAY-{}"),
        ("report_export",    "reports/finance-{}"),
        ("ledger_view",      "ledger/entry-{}"),
    ],
    "Marketing": [
        ("campaign_dashboard", "campaign/{}"),
        ("analytics_view",     "analytics/page-{}"),
        ("content_update",     "content/post-{}"),
        ("report_export",      "reports/mktg-{}"),
        ("lead_review",        "leads/{}"),
        ("social_monitor",     "social/channel-{}"),
    ],
    "Operations": [
        ("ticket_update",        "ticket/TKT-{}"),
        ("monitoring_dashboard", "dashboard/node-{}"),
        ("system_check",         "system/host-{}"),
        ("incident_report",      "incident/INC-{}"),
        ("capacity_review",      "capacity/region-{}"),
        ("alert_acknowledge",    "alert/{}"),
    ],
    "Sales": [
        ("crm_update",       "crm/account-{}"),
        ("deal_view",        "deals/DEAL-{}"),
        ("contact_view",     "contacts/{}"),
        ("pipeline_review",  "pipeline/stage-{}"),
        ("quote_generation", "quotes/Q-{}"),
        ("email_send",       "email/thread-{}"),
    ],
}

# Fallback for users with an unrecognised or missing department.
_DEFAULT_EVENTS: list[tuple[str, str]] = [
    ("dashboard_view", "dashboard/{}"),
    ("report_export",  "reports/{}"),
    ("profile_update", "profile/{}"),
]

# Base probability that an active user acts on any given tick at full momentum.
_EVENT_CHANCE_BASE = 0.40

# Momentum decay half-life in seconds.  At 30 minutes idle the chance is ~8 %.
_MOMENTUM_HALFLIFE = 1800.0

# Minimum momentum floor so very-idle sessions retain a small trickle of events.
_MOMENTUM_MIN = 0.05


def _momentum(session: dict, now) -> float:
    """
    Exponential decay factor based on idle time since the session's last event.

    Returns a value in [_MOMENTUM_MIN, 1.0].  Sessions with no last_event_at
    (e.g., pre-existing sessions loaded before this feature was added) return
    the base chance directly.
    """
    last = session.get("last_event_at")
    if last is None:
        return 1.0
    idle_seconds = (now - last).total_seconds()
    if idle_seconds <= 0:
        return 1.0
    return max(_MOMENTUM_MIN, math.exp(-idle_seconds / _MOMENTUM_HALFLIFE))


def generate(active_user_sessions: dict, user_map: dict, now) -> list:
    """
    Produce activity events for currently logged-in users.

    Mutates active_user_sessions in-place to update "last_event_at" for users
    who generated a normal event this tick.

    Args:
        active_user_sessions: dict  user_id -> session dict.
                              Session dicts must contain "session_id"; they may
                              optionally contain "last_event_at" for momentum.
        user_map:             dict  user_id -> user dict (must contain "department")
        now:                  current simulated datetime

    Returns:
        List of tuples: (time, user_id, session_id, event_type, resource)
    """
    rows = []

    for user_id, session in active_user_sessions.items():
        user   = user_map.get(user_id)
        dept   = user["department"] if user else None
        events = _DEPT_EVENTS.get(dept, _DEFAULT_EVENTS)

        # ── Data exfiltration burst ───────────────────────────────────────────
        # Injected independently of the normal event chance so it can fire even
        # when the user would not otherwise have acted this tick.
        if random.random() < ANOMALY_RATES["exfil_chance"]:
            burst_count = random.randint(6, 10)
            for i in range(burst_count):
                # Back-date into the last 2 minutes to look like a download batch.
                t = now - timedelta(seconds=random.randint(0, 120))
                rows.append((t, user_id, session["session_id"], "report_export",
                              f"reports/bulk-{random.randint(1000, 9999)}-{i}"))
            # Do not update last_event_at for exfil bursts — they appear as
            # historical events, not real-time activity.
            continue

        # ── Normal event (momentum-gated) ─────────────────────────────────────
        m = _momentum(session, now)
        if random.random() >= _EVENT_CHANCE_BASE * m:
            continue

        event_type, resource_fmt = random.choice(events)
        resource = resource_fmt.format(random.randint(1, 999))

        # Backdate slightly so the event timestamp falls within the tick window.
        t = now - timedelta(seconds=random.randint(0, 2))
        rows.append((t, user_id, session["session_id"], event_type, resource))

        # Update session momentum timestamp in-place.
        session["last_event_at"] = now

    return rows
