"""Winter mode: plants hardly grow then, so water less often and don't feed."""

from datetime import date, datetime, timedelta

import house_plants

OFF = "off"
WINTERS = {"north": (11, 12, 1, 2), "south": (5, 6, 7, 8)}

PAUSED = 0
# For a plant that isn't in our list. Careful, as asking too early does no harm:
# there is always "Still wet".
WATER_STRETCH = 1.25


def is_winter(winter: str | None, day: date) -> bool:
    return day.month in WINTERS.get(winter or OFF, ())


def winter_end(winter: str, day: date) -> date:
    """The first day after the winter that `day` is in."""
    month = WINTERS[winter][-1] + 1
    return date(day.year + (day.month >= month), month, 1)


def usual_winter_days(task_type: str, days: int, species: str | None) -> int:
    """Days between two times in winter, going by the interval for the rest of
    the year. PAUSED if it is better left until spring."""
    known = house_plants.advice_for(species)
    if task_type == "water":
        return int(days * (known.winter_stretch if known else WATER_STRETCH) + 0.5)
    if task_type == "fertilize" and not (known and known.feeds_in_winter):
        return PAUSED
    return days


def due_at(base: datetime, days: int, winter_days: int, winter: str | None) -> datetime:
    """When a task that was done at `base` is due again.

    A winter day counts for less than another day, or for nothing if the task is
    paused. So an interval that is partly in winter ends up in between, and in
    spring not every plant needs feeding on the same day.
    """
    if winter not in WINTERS or winter_days == days:
        return base + timedelta(days=days)
    # In whole numbers: a usual day is 1/days of the interval, a winter day is
    # 1/winter_days of it. Both times days * winter_days.
    usual, cold = (winter_days, days) if winter_days else (1, 0)
    needed = days * usual
    passed = count = 0
    while passed < needed:
        passed += cold if is_winter(winter, base + timedelta(days=count)) else usual
        count += 1
    return base + timedelta(days=count)
