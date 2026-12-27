from datetime import UTC, date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core import away
from core.clock import utcnow, zone_named
from core.database import get_db
from core.security import get_current_user
from models.plant import Plant
from models.user import User
from models.watering import CareSchedule

router = APIRouter(prefix="/away", tags=["away"])

LONGEST = timedelta(days=180)
FURTHEST = timedelta(days=365)


class AwayPlant(BaseModel):
    id: int
    name: str
    species: str | None
    photo_url: str | None
    location: str | None
    how: str | None  # how to water it


class AwayVisit(BaseModel):
    day: date
    plant_ids: list[int]


class AwayPlan(BaseModel):
    plants: list[AwayPlant]
    before: list[int]  # to water on the day you leave
    visits: list[AwayVisit]
    no_schedule: list[int]  # nobody knows when to water these


def _ids(tasks: list[CareSchedule]) -> list[int]:
    return list(dict.fromkeys(task.plant_id for task in tasks))


@router.get("", response_model=AwayPlan)
def plan_trip(
    leave: date,
    back: date,
    timezone: str | None = None,  # IANA name, to know which day it is there
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """What to water before a trip, and what a plant sitter has to do.

    Only watering: feeding, misting and repotting can wait until you're back.
    """
    now, zone = utcnow(), zone_named(timezone) or UTC
    today = now.replace(tzinfo=UTC).astimezone(zone).date()
    if leave < today:
        raise HTTPException(422, "The day you leave has already passed.")
    if back <= leave:
        raise HTTPException(422, "You can only be back after the day you leave.")
    if back - leave > LONGEST or leave - today > FURTHEST:
        raise HTTPException(
            422, "That's too far ahead. Pick a trip of at most 180 days, within a year."
        )

    plants = db.query(Plant).filter(Plant.owner_id == current_user.id).all()
    plants.sort(key=lambda plant: plant.name.lower())
    watering = {
        plant.id: [
            task
            for task in plant.care_schedules
            if task.task_type == "water" and task.is_active and task.next_due_at
        ]
        for plant in plants
    }
    tasks = [task for plant in plants for task in watering[plant.id]]
    before, visits = away.plan(tasks, leave, back, zone, now)
    return AwayPlan(
        plants=[
            AwayPlant(
                id=plant.id,
                name=plant.name,
                species=plant.species,
                photo_url=plant.photo_url,
                location=plant.location,
                how=next((t.notes for t in watering[plant.id] if t.notes), None),
            )
            for plant in plants
        ],
        before=_ids(before),
        visits=[
            AwayVisit(day=visit.day, plant_ids=_ids(visit.tasks)) for visit in visits
        ],
        no_schedule=[plant.id for plant in plants if not watering[plant.id]],
    )
