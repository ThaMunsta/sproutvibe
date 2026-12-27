from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.database import get_db
from core.households import get_household_plant, household_plants
from core.reminders import (
    DONE_WORDS,
    deliver,
    first_name,
    follow_up,
    read_action_token,
    task_state,
)
from core.security import get_current_user
from models.user import User
from models.watering import CareSchedule

router = APIRouter(prefix="/plants/{plant_id}/schedules", tags=["schedules"])


class ScheduleOut(BaseModel):
    id: int
    plant_id: int
    task_type: str
    frequency_days: int
    notify_days_before: int
    last_done_at: datetime | None
    last_done_by: str | None  # name
    next_due_at: datetime | None
    snoozed_until: datetime | None
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class ScheduleCreate(BaseModel):
    task_type: str = "water"
    frequency_days: int
    notify_days_before: int = 0
    last_done_at: datetime | None = None


class ScheduleUpdate(BaseModel):
    task_type: str | None = None
    frequency_days: int | None = None
    notify_days_before: int | None = None
    is_active: bool | None = None


class SnoozeRequest(BaseModel):
    days: int | None = Field(default=None, ge=1, le=30)


def _get_schedule(
    plant_id: int, schedule_id: int, db: Session, user: User
) -> CareSchedule:
    get_household_plant(plant_id, db, user)
    schedule = (
        db.query(CareSchedule)
        .filter(CareSchedule.id == schedule_id, CareSchedule.plant_id == plant_id)
        .first()
    )
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")
    return schedule


def _compute_next_due(last_done_at: datetime | None, frequency_days: int) -> datetime:
    base = last_done_at or datetime.utcnow()
    return base + timedelta(days=frequency_days)


def _default_snooze_days(frequency_days: int) -> int:
    """About a quarter of the interval: 1 day for a fern, a week for a cactus."""
    return max(1, min(7, round(frequency_days / 4)))


def _complete(
    schedule: CareSchedule, user: User, db: Session, background: BackgroundTasks
) -> None:
    """Mark done and let the others who were reminded know."""
    now = datetime.utcnow()
    schedule.last_done_at = now
    schedule.last_done_by_id = user.id
    schedule.next_due_at = _compute_next_due(now, schedule.frequency_days)
    schedule.snoozed_until = None
    db.commit()
    done = DONE_WORDS.get(schedule.task_type, "Done")
    pushes = follow_up(
        db,
        schedule,
        user,
        title=f"{first_name(user)} took care of {schedule.plant.name}",
        body=f"{done}, so there's nothing left for you to do.",
    )
    background.add_task(deliver, pushes)


def _postpone(
    schedule: CareSchedule,
    days: int | None,
    user: User,
    db: Session,
    background: BackgroundTasks,
) -> None:
    now = datetime.utcnow()
    check_at = now + timedelta(
        days=days or _default_snooze_days(schedule.frequency_days)
    )
    # Never pull a task that is not due yet closer than it already was.
    if schedule.next_due_at:
        check_at = max(check_at, schedule.next_due_at)
    schedule.next_due_at = check_at
    schedule.snoozed_until = check_at
    db.commit()
    wait = max(1, round((check_at - now).total_seconds() / 86400))
    reason = "The soil is still wet. " if schedule.task_type == "water" else ""
    pushes = follow_up(
        db,
        schedule,
        user,
        title=f"{first_name(user)} checked {schedule.plant.name}",
        body=f"{reason}Next check in {wait} day{'s' if wait != 1 else ''}.",
    )
    background.add_task(deliver, pushes)


@router.get("/", response_model=list[ScheduleOut])
def list_schedules(
    plant_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_household_plant(plant_id, db, current_user)
    return db.query(CareSchedule).filter(CareSchedule.plant_id == plant_id).all()


@router.post("/", response_model=ScheduleOut, status_code=201)
def create_schedule(
    plant_id: int,
    data: ScheduleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_household_plant(plant_id, db, current_user)
    next_due = _compute_next_due(data.last_done_at, data.frequency_days)
    schedule = CareSchedule(
        plant_id=plant_id,
        task_type=data.task_type,
        frequency_days=data.frequency_days,
        notify_days_before=data.notify_days_before,
        last_done_at=data.last_done_at,
        next_due_at=next_due,
    )
    db.add(schedule)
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
    schedule = _get_schedule(plant_id, schedule_id, db, current_user)
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(schedule, field, value)
    db.commit()
    db.refresh(schedule)
    return schedule


@router.post("/{schedule_id}/done", response_model=ScheduleOut)
def mark_done(
    plant_id: int,
    schedule_id: int,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark a task as done — resets last_done_at to now and recalculates next_due_at."""
    schedule = _get_schedule(plant_id, schedule_id, db, current_user)
    _complete(schedule, current_user, db, background)
    db.refresh(schedule)
    return schedule


@router.post("/{schedule_id}/snooze", response_model=ScheduleOut)
def snooze_schedule(
    plant_id: int,
    schedule_id: int,
    data: SnoozeRequest,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Postpone a task without marking it done, e.g. because the soil is still wet."""
    schedule = _get_schedule(plant_id, schedule_id, db, current_user)
    _postpone(schedule, data.days, current_user, db, background)
    db.refresh(schedule)
    return schedule


@router.delete("/{schedule_id}", status_code=204)
def delete_schedule(
    plant_id: int,
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    schedule = _get_schedule(plant_id, schedule_id, db, current_user)
    db.delete(schedule)
    db.commit()


# Global endpoints — across all of the household's plants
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
    """Return all active schedules across all of the household's plants."""
    now = datetime.utcnow()
    plant_ids = [p.id for p in household_plants(db, current_user)]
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
    """Return all active schedules that are due (next_due_at <= now) for the household."""
    now = datetime.utcnow()
    plant_ids = [p.id for p in household_plants(db, current_user)]
    return (
        db.query(CareSchedule)
        .filter(
            CareSchedule.plant_id.in_(plant_ids),
            CareSchedule.is_active,
            CareSchedule.next_due_at <= now,
        )
        .all()
    )


class NotificationAction(BaseModel):
    token: str
    action: Literal["done", "snooze"]


class NotificationActionOut(BaseModel):
    status: Literal["ok", "already"]
    message: str


@router_global.post("/notification-action", response_model=NotificationActionOut)
def notification_action(
    data: NotificationAction,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """A button on a reminder. The token in the notification stands in for a login."""
    claims = read_action_token(data.token)
    user = db.get(User, claims["uid"]) if claims else None
    if not user or claims["tv"] != (user.token_version or 0):
        raise HTTPException(401, "This reminder is too old to use.")
    schedule = db.get(CareSchedule, claims["sid"])
    # Checked again now: they may have left the household since the reminder.
    if not schedule or schedule.plant.household_id != user.household_id:
        raise HTTPException(404, "This task no longer exists.")

    name = schedule.plant.name
    if not schedule.next_due_at or task_state(schedule) != claims["state"]:
        doer = schedule.last_done_by_user
        if schedule.snoozed_until:
            message = f"{name} was already checked and postponed."
        elif doer:
            who = "You" if doer.id == user.id else first_name(doer)
            message = f"{who} already took care of {name}."
        else:
            message = f"{name} isn't due right now."
        return {"status": "already", "message": message}

    if data.action == "done":
        _complete(schedule, user, db, background)
        return {"status": "ok", "message": f"{name} is taken care of."}
    _postpone(schedule, None, user, db, background)
    return {"status": "ok", "message": f"We'll ask about {name} again later."}
