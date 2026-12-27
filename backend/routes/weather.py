from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.orm import Session

from core import weather
from core.database import get_db
from core.security import get_current_user
from models.user import User

router = APIRouter(prefix="/weather", tags=["weather"])


class PlantName(BaseModel):
    id: int
    name: str

    model_config = ConfigDict(from_attributes=True)


class WeatherOut(BaseModel):
    place: str
    updated_at: datetime
    high: float | None  # °C
    rain: float | None  # mm
    is_hot: bool
    low_tonight: float | None  # only if that is too cold for some plants
    too_cold_for: list[PlantName]


class Place(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class PlaceOut(BaseModel):
    name: str | None  # None until you choose one
    updated_at: datetime | None  # when we last got the weather there


def _reschedule(user: User) -> None:
    for plant in user.plants:
        for schedule in plant.care_schedules:
            schedule.reschedule()


@router.get("", response_model=WeatherOut | None)
def get_weather(current_user: User = Depends(get_current_user)):
    """Today's weather for the plants outside, or null if there is none to show."""
    now = datetime.utcnow()
    today = weather.today(current_user, now)
    if not today:
        return None
    low, plants = weather.cold_tonight(current_user, now) or (None, [])
    return WeatherOut(
        place=current_user.place,
        updated_at=current_user.weather_at,
        high=today.high,
        rain=today.rain,
        is_hot=today.high is not None and today.high >= weather.HOT,
        low_tonight=low,
        too_cold_for=plants,
    )


@router.get("/places", response_model=list[Place])
def find_places(
    q: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2)],
    _user: User = Depends(get_current_user),
):
    """Look up a town or postcode, to choose where you live."""
    try:
        return weather.find_places(q)
    except (httpx.HTTPError, ValueError, LookupError):
        raise HTTPException(
            502, "The weather service can't be reached right now."
        ) from None


@router.get("/place", response_model=PlaceOut)
def get_place(current_user: User = Depends(get_current_user)):
    return PlaceOut(name=current_user.place, updated_at=current_user.weather_at)


@router.put("/place", response_model=PlaceOut)
def set_place(
    data: Place,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    weather.set_place(db, current_user, data.name, data.latitude, data.longitude)
    _reschedule(current_user)
    db.commit()
    # Without an answer it is tried again every hour
    weather.refresh(db, current_user)
    return get_place(current_user)


@router.delete("/place", response_model=PlaceOut)
def remove_place(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    weather.clear_place(db, current_user)
    _reschedule(current_user)
    db.commit()
    return get_place(current_user)
