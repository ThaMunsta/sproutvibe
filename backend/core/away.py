"""What to water before a trip, and what somebody else has to water during it."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo

from models.watering import CareSchedule


@dataclass
class Visit:
    day: date
    tasks: list[CareSchedule]


def _noon(day: date, zone: tzinfo) -> datetime:
    return datetime.combine(day, time(12), zone).astimezone(UTC).replace(tzinfo=None)


def _day(moment: datetime, zone: tzinfo) -> date:
    return moment.replace(tzinfo=UTC).astimezone(zone).date()


def _day_after(task: CareSchedule, done: date, zone: tzinfo) -> date:
    """The day it is due again after it was done on `done`."""
    return max(_day(task.due_after(_noon(done, zone)), zone), done + timedelta(days=1))


def _interval(task: CareSchedule, done: date, zone: tzinfo) -> int:
    return (_day_after(task, done, zone) - done).days


def _leeway(task: CareSchedule, day: date, zone: tzinfo) -> int:
    """How many days it can shift without harm, the same as for "Still wet"."""
    return max(1, min(7, round(_interval(task, day, zone) / 4)))


def plan(
    tasks: Iterable[CareSchedule],
    leave: date,
    back: date,
    zone: tzinfo,
    now: datetime,
) -> tuple[list[CareSchedule], list[Visit]]:
    """What to do on the day you leave, and the visits needed until you're back.

    Nothing is ever planned later than it is due. To save visits a task can come
    a bit early: when somebody is there anyway if it is nearly due, and on the
    day you leave if it is halfway.
    """
    due = {}
    for task in tasks:
        day = _day(max(task.next_due_at, now), zone)
        while day < leave:  # you're still home, so it gets done on time
            day = _day_after(task, day, zone)
        due[task] = day

    before = [
        task
        for task, day in due.items()
        if day <= leave
        or (day < back and (day - leave).days <= _interval(task, leave, zone) / 2)
    ]
    for task in before:
        due[task] = _day_after(task, leave, zone)

    visits = []
    while (day := min(due.values(), default=back)) < back:
        visit = Visit(
            day,
            [
                task
                for task, when in due.items()
                if when < back and (when - day).days <= _leeway(task, day, zone)
            ],
        )
        for task in visit.tasks:
            due[task] = _day_after(task, day, zone)
        visits.append(visit)
    return before, visits
