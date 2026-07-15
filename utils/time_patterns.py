# utils/time_patterns.py
"""
Time-based activity multipliers for the simulation.

Provides two functions consumed by generators/sessions.py and
generators/user_events.py to make traffic follow realistic daily and
weekly rhythms instead of a flat random process.

load_factor(hour, department):
    Double-peaked Gaussian curve representing a typical office workday
    (morning peak ~10am, afternoon peak ~2-3pm, near-zero overnight).
    Department overrides tune the peaks to match real-world patterns
    (Finance is busy at market open, Operations has a later secondary peak).

day_factor(weekday, is_developer):
    Scales all activity down sharply on weekends.  Developers stay more
    active on Saturdays than regular users since on-call and side work
    is more common in engineering roles.
"""
import math


# ── Department curve parameters: (peak1_hour, peak2_hour, curve_width) ────────
# All hours are UTC.  peak1 is the morning peak, peak2 the afternoon peak.
# curve_width controls how sharp the peak is — smaller = sharper.
_DEPT_CURVES: dict[str, tuple[int, int, float]] = {
    "Engineering":  (10, 15, 3.0),   # Broad, steady through the day
    "Finance":      ( 9, 14, 2.0),   # Sharp 9am open, 2pm close-of-business
    "HR":           ( 9, 13, 2.5),   # Morning-heavy
    "Marketing":    (10, 15, 3.0),   # Similar to Engineering
    "Operations":   ( 8, 16, 2.5),   # Wider hours, early start
    "Sales":        (10, 14, 2.5),   # Standard business hours
}
_DEFAULT_CURVE = (10, 14, 3.0)

# Developer curve: skewed later than regular users, wider (async standups etc.)
_DEV_CURVE = (11, 15, 3.5)

# Minimum floor so overnight isn't completely dead (on-call, international teams)
_MIN_FACTOR = 0.05


def _gaussian(x: float, mu: float, sigma: float) -> float:
    return math.exp(-0.5 * ((x - mu) / sigma) ** 2)


def load_factor(hour: int, department: str | None = None, is_developer: bool = False) -> float:
    """
    Returns a 0.05–1.0 activity multiplier for the given UTC hour of day.

    Args:
        hour:         0–23 UTC hour from sim_clock.now()
        department:   user department string (uses default curve if None or unknown)
        is_developer: use developer-specific curve instead of department curve
    """
    if is_developer:
        peak1, peak2, width = _DEV_CURVE
    else:
        peak1, peak2, width = _DEPT_CURVES.get(department or "", _DEFAULT_CURVE)

    factor = max(
        _gaussian(hour, peak1, width),
        _gaussian(hour, peak2, width),
    )
    return max(_MIN_FACTOR, factor)


def day_factor(weekday: int, is_developer: bool = False) -> float:
    """
    Returns a 0.0–1.0 multiplier based on day of week.

    Args:
        weekday:      0 = Monday … 6 = Sunday  (datetime.weekday() convention)
        is_developer: developers are more active on weekends than regular users
    """
    if weekday < 5:    # Mon–Fri
        return 1.0
    elif weekday == 5: # Saturday
        return 0.35 if is_developer else 0.15
    else:              # Sunday
        return 0.15 if is_developer else 0.05


def combined_factor(hour: int, weekday: int,
                    department: str | None = None,
                    is_developer: bool = False) -> float:
    """Convenience wrapper: day_factor × load_factor."""
    return day_factor(weekday, is_developer) * load_factor(hour, department, is_developer)
