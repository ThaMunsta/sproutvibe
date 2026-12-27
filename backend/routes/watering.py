from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.database import get_db
from core.security import get_current_user
from models.plant import Plant
from models.user import User
from models.watering import CareSchedule

router = APIRouter(prefix="/plants/{plant_id}/schedules", tags=["schedules"])


class ScheduleOut(BaseModel):
    id: int
    plant_id: int
    task_type: str
    frequency_days: int
    winter_days: int | None  # None: automatic, 0: paused
    auto_winter_days: int | None  # what automatic means here, None: no winter mode
    paused_until: date | None
    follows_weather: bool  # outside, and we know where
    rained_on: date | None  # rain did the watering that day
    notify_days_before: int
    last_done_at: datetime | None
    next_due_at: datetime | None
    snoozed_until: datetime | None
    notes: str | None
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class ScheduleDone(ScheduleOut):
    # Set when "soil still wet" showed the interval is too short for this plant.
    suggested_frequency_days: int | None = None
    # What it is now, and whether that is the interval for winter
    current_days: int
    in_winter: bool


class ScheduleCreate(BaseModel):
    task_type: str = "water"
    frequency_days: int
    winter_days: int | None = Field(default=None, ge=0, le=3650)
    notify_days_before: int = 0
    last_done_at: datetime | None = None
    notes: str | None = None


class ScheduleUpdate(BaseModel):
    task_type: str | None = None
    frequency_days: int | None = None
    # Unlike the others this can be set to null, which makes it automatic again
    winter_days: int | None = Field(default=None, ge=0, le=3650)
    notify_days_before: int | None = None
    is_active: bool | None = None
    notes: str | None = None  # empty string clears it


class SnoozeRequest(BaseModel):
    days: int | None = Field(default=None, ge=1, le=30)


def _get_plant(plant_id: int, db: Session, user: User) -> Plant:
    plant = (
        db.query(Plant).filter(Plant.id == plant_id, Plant.owner_id == user.id).first()
    )
    if not plant:
        raise HTTPException(status_code=404, detail="Plant not found")
    return plant


def _default_snooze_days(frequency_days: int) -> int:
    """About a quarter of the interval: 1 day for a fern, a week for a cactus."""
    return max(1, min(7, round(frequency_days / 4)))


def _suggest_frequency(schedule: CareSchedule, now: datetime) -> int | None:
    """Days the soil really took to dry, if that is longer than the schedule.

    Measured to the re-check date rather than to now, so watering late after
    the reminder does not inflate the suggestion.
    """
    if (
        schedule.task_type != "water"
        or not schedule.snoozed_until
        or not schedule.last_done_at
    ):
        return None
    dry_at = min(now, schedule.snoozed_until)
    days = round(schedule.days_to_dry(dry_at) or 0)
    return days if days > schedule.days_at(now) else None


@router.get("/", response_model=list[ScheduleOut])
def list_schedules(
    plant_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _get_plant(plant_id, db, current_user)
    return db.query(CareSchedule).filter(CareSchedule.plant_id == plant_id).all()


@router.post("/", response_model=ScheduleOut, status_code=201)
def create_schedule(
    plant_id: int,
    data: ScheduleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    schedule = CareSchedule(
        plant=_get_plant(plant_id, db, current_user),
        task_type=data.task_type,
        frequency_days=data.frequency_days,
        winter_days=data.winter_days,
        notify_days_before=data.notify_days_before,
        last_done_at=data.last_done_at,
        notes=data.notes or None,
    )
    db.add(schedule)
    schedule.next_due_at = schedule.due_after(data.last_done_at or datetime.utcnow())
    db.commit()
    db.refresh(schedule)
    return schedule


@router.patch("/{schedule_id}", response_model=ScheduleOut)
def update_schedule(
    plant_id: int,
    schedule_id: int,
    data: ScheduleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _get_plant(plant_id, db, current_user)
    schedule = (
        db.query(CareSchedule)
        .filter(CareSchedule.id == schedule_id, CareSchedule.plant_id == plant_id)
        .first()
    )
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    old_interval = (schedule.frequency_days, schedule.winter_days)
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(schedule, field, value)
    if "winter_days" in data.model_fields_set:
        schedule.winter_days = data.winter_days
    schedule.notes = schedule.notes or None
    if (schedule.frequency_days, schedule.winter_days) != old_interval:
        # Without this a new interval only took effect after the next "done".
        schedule.snoozed_until = None
        schedule.reschedule()
    db.commit()
    db.refresh(schedule)
    return schedule


@router.post("/{schedule_id}/done", response_model=ScheduleDone)
def mark_done(
    plant_id: int,
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark a task as done — resets last_done_at to now and recalculates next_due_at."""
    _get_plant(plant_id, db, current_user)
    schedule = (
        db.query(CareSchedule)
        .filter(CareSchedule.id == schedule_id, CareSchedule.plant_id == plant_id)
        .first()
    )
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    now = datetime.utcnow()
    suggested = _suggest_frequency(schedule, now)
    schedule.last_done_at = now
    schedule.next_due_at = schedule.due_after(now)
    schedule.snoozed_until = None
    db.commit()
    db.refresh(schedule)
    return ScheduleDone(
        **ScheduleOut.model_validate(schedule).model_dump(),
        suggested_frequency_days=suggested,
        current_days=schedule.days_at(now),
        in_winter=schedule.is_winter(now),
    )


@router.post("/{schedule_id}/snooze", response_model=ScheduleOut)
def snooze_schedule(
    plant_id: int,
    schedule_id: int,
    data: SnoozeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Postpone a task without marking it done, e.g. because the soil is still wet."""
    _get_plant(plant_id, db, current_user)
    schedule = (
        db.query(CareSchedule)
        .filter(CareSchedule.id == schedule_id, CareSchedule.plant_id == plant_id)
        .first()
    )
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    now = datetime.utcnow()
    days = data.days or _default_snooze_days(
        schedule.days_at(now) or schedule.frequency_days
    )
    check_at = now + timedelta(days=days)
    # Never pull a task that is not due yet closer than it already was.
    if schedule.next_due_at:
        check_at = max(check_at, schedule.next_due_at)
    schedule.next_due_at = check_at
    schedule.snoozed_until = check_at
    db.commit()
    db.refresh(schedule)
    return schedule


@router.delete("/{schedule_id}", status_code=204)
def delete_schedule(
    plant_id: int,
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _get_plant(plant_id, db, current_user)
    schedule = (
        db.query(CareSchedule)
        .filter(CareSchedule.id == schedule_id, CareSchedule.plant_id == plant_id)
        .first()
    )
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    db.delete(schedule)
    db.commit()


# Global endpoint — get all due tasks across all user's plants
router_global = APIRouter(prefix="/schedules", tags=["schedules"])


class PlantScheduleSummary(BaseModel):
    plant_id: int
    task_type: str
    next_due_at: datetime
    days_until: int  # negative = overdue


@router_global.get("/summary", response_model=list[PlantScheduleSummary])
def get_schedule_summary(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """Return all active schedules across all of the current user's plants."""
    now = datetime.utcnow()
    plant_ids = [
        p.id for p in db.query(Plant).filter(Plant.owner_id == current_user.id).all()
    ]
    if not plant_ids:
        return []

    rows = (
        db.query(CareSchedule)
        .filter(
            CareSchedule.plant_id.in_(plant_ids),
            CareSchedule.is_active,
            CareSchedule.next_due_at is not None,
        )
        .order_by(CareSchedule.next_due_at)
        .all()
    )

    result = []
    for s in rows:
        if s.is_paused(now):
            continue
        delta = s.next_due_at - now
        # Use round() to match date-fns formatDistanceToNow behaviour on the frontend
        days_until = round(delta.total_seconds() / 86400)
        result.append(
            PlantScheduleSummary(
                plant_id=s.plant_id,
                task_type=s.task_type,
                next_due_at=s.next_due_at,
                days_until=days_until,
            )
        )
    return result


@router_global.get("/due", response_model=list[ScheduleOut])
def get_due_tasks(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """Return all active schedules that are due (next_due_at <= now) for the current user."""
    now = datetime.utcnow()
    plant_ids = [
        p.id for p in db.query(Plant).filter(Plant.owner_id == current_user.id).all()
    ]
    due = (
        db.query(CareSchedule)
        .filter(
            CareSchedule.plant_id.in_(plant_ids),
            CareSchedule.is_active,
            CareSchedule.next_due_at <= now,
        )
        .all()
    )
    return [s for s in due if not s.is_paused(now)]
