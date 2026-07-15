# utils/sim_clock.py
"""
Simulation clock that maps real elapsed time to simulated time.

  sim_time = sim_start + elapsed_real * speed

Call init() once at startup.  Call update() whenever speed or day changes
at runtime — it re-anchors so the current sim time is preserved and then
applies any day shift on top of it.
"""
import time as _time
from datetime import datetime, timezone, timedelta
from config import SIM_TIME_OFFSET_HOURS, SIM_TIME_SPEED, SIM_TIME_DAY_OFFSET

_real_start: float | None = None
_sim_start:  datetime | None = None
_speed:      float = SIM_TIME_SPEED


def init(speed: float | None = None,
         offset_hours: float | None = None,
         day_offset: int = 0) -> None:
    """
    Anchor the simulation clock to the current real time.

    speed        – sim seconds per real second (default: SIM_TIME_SPEED from config)
    offset_hours – shift the initial sim time forward/backward by N hours relative
                   to UTC now (default: SIM_TIME_OFFSET_HOURS from config)
    day_offset   – shift the initial sim date forward/backward by N whole days
                   (default: SIM_TIME_DAY_OFFSET from config; 0 = real calendar day)
    """
    global _real_start, _sim_start, _speed
    _speed      = speed if speed is not None else SIM_TIME_SPEED
    _real_start = _time.monotonic()
    _sim_start  = datetime.now(timezone.utc) + timedelta(
        hours=(offset_hours if offset_hours is not None else SIM_TIME_OFFSET_HOURS),
        days=int(day_offset),
    )


def update(speed: float | None = None, day_delta: int = 0) -> None:
    """
    Change simulation speed and/or shift the simulated day without jumping the clock.

    Captures the current sim time, then re-anchors _real_start and _sim_start to
    that instant — so now() returns the same value before and after a speed-only call.

    day_delta – whole days to shift the clock forward (+) or backward (-).
                Pass 0 (the default) for a speed-only change.
    """
    global _real_start, _sim_start, _speed
    current     = now()
    _real_start = _time.monotonic()
    _sim_start  = current + timedelta(days=int(day_delta))
    if speed is not None:
        _speed = speed


def get_speed() -> float:
    """Returns the current simulation speed multiplier."""
    return _speed


def now() -> datetime:
    """Returns the current simulated UTC datetime."""
    if _real_start is None:
        return datetime.now(timezone.utc)
    elapsed_real = _time.monotonic() - _real_start
    return _sim_start + timedelta(seconds=elapsed_real * _speed)
