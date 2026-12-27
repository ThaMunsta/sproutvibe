"""Weather for plants that live outside.

It comes from Open-Meteo, which is free for non-commercial use and needs no
key. Nothing is requested until somebody looks up where they live. After that
only the place is sent, rounded to about 10 km.
"""

import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import or_
from sqlalchemy.orm import Session

import house_plants
from core.config import USER_AGENT
from models.plant import Plant
from models.user import User
from models.weather import WeatherDay

logger = logging.getLogger(__name__)

PLACES_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
FIELDS = {
    "high": "temperature_2m_max",
    "low": "temperature_2m_min",
    "rain": "rain_sum",
    "evaporation": "et0_fao_evapotranspiration",
}
PAST_DAYS = 31  # to begin with, after that they add up
KEEP_DAYS = 120
REFRESH_AFTER = timedelta(hours=2, minutes=30)

# An interval is for a usual summer day, on which this many mm evaporate. A day
# counts for more or less than that, within reason.
USUAL_EVAPORATION = 4.0
SLOWEST, FASTEST = 0.25, 2.0
# Rain that waters a pot all by itself, and rain that only wets the leaves (mm)
FULL_RAIN, DRIZZLE = 10.0, 2.0

HOT = 32  # °C, when a pot may not make it to the next morning
# For plants we don't know. Pots on the ground freeze before the air does.
FROST = 2


# ── Open-Meteo ───────────────────────────────────────────────────────────────


def _get(url: str, **params) -> dict:
    with httpx.Client(timeout=10) as client:
        resp = client.get(url, params=params, headers={"User-Agent": USER_AGENT})
        resp.raise_for_status()
        return resp.json()


def find_places(query: str) -> list[dict]:
    """Towns with this name or postcode. Raises httpx.HTTPError or ValueError."""
    found = _get(PLACES_URL, name=query, count=6, language="en", format="json")
    return [
        {
            "name": ", ".join(
                dict.fromkeys(
                    part
                    for part in (p.get("name"), p.get("admin1"), p.get("country"))
                    if part
                )
            ),
            "latitude": p["latitude"],
            "longitude": p["longitude"],
        }
        for p in found.get("results") or []
    ]


def _fetch(latitude: float, longitude: float) -> tuple[str, list[dict]] | None:
    """The timezone there and its days, or None if there is no answer."""
    try:
        data = _get(
            WEATHER_URL,
            latitude=latitude,
            longitude=longitude,
            daily=",".join(FIELDS.values()),
            timezone="auto",
            past_days=PAST_DAYS,
            forecast_days=7,
        )
        daily = data["daily"]
        days = [
            {"day": date.fromisoformat(day)}
            | {name: daily[field][i] for name, field in FIELDS.items()}
            for i, day in enumerate(daily["time"])
        ]
        return ZoneInfo(data["timezone"]).key, days
    except (httpx.HTTPError, ValueError, LookupError, TypeError, OSError) as exc:
        # Not the error itself: that has the address in it, and so the place.
        status = getattr(getattr(exc, "response", None), "status_code", None)
        logger.warning("Weather lookup failed: %s", status or type(exc).__name__)
        return None


def _store(db: Session, user: User, zone: str, days: list[dict]) -> None:
    oldest = datetime.utcnow().date() - timedelta(days=KEEP_DAYS)
    known = {day.day: day for day in user.weather if day.day >= oldest}
    for values in days:
        day = known.setdefault(values["day"], WeatherDay())
        for name, value in values.items():
            setattr(day, name, value)
    user.weather = list(known.values())
    user.timezone = zone
    user.weather_at = datetime.utcnow()
    for plant in user.plants:
        if plant.outdoors:
            for schedule in plant.care_schedules:
                schedule.reschedule()
    db.commit()


def refresh(db: Session, user: User) -> None:
    """Get the weather for one account and move its due dates along."""
    if fetched := _fetch(user.latitude, user.longitude):
        _store(db, user, *fetched)


def refresh_all(db: Session) -> None:
    """The same for every account that is due for it, one request per place."""
    due = (
        db.query(User.id, User.latitude, User.longitude)
        .filter(
            User.place.isnot(None),
            or_(
                User.weather_at.is_(None),
                User.weather_at < datetime.utcnow() - REFRESH_AFTER,
            ),
        )
        .all()
    )
    places = defaultdict(list)
    for user_id, *place in due:
        places[tuple(place)].append(user_id)
    db.commit()  # don't hold on to the database while waiting for an answer
    for place, user_ids in places.items():
        fetched = _fetch(*place)
        for user_id in user_ids if fetched else ():
            user = db.get(User, user_id, populate_existing=True)
            # They may have moved, or be gone, in the meantime.
            if user and (user.latitude, user.longitude) == place:
                _store(db, user, *fetched)


def set_place(
    db: Session, user: User, name: str, latitude: float, longitude: float
) -> None:
    clear_place(db, user)
    user.place = name
    user.latitude = round(latitude, 1)
    user.longitude = round(longitude, 1)


def clear_place(db: Session, user: User) -> None:
    user.weather = []
    user.place = user.latitude = user.longitude = None
    user.timezone = user.weather_at = None


# ── What it does to a pot ────────────────────────────────────────────────────


def local(user: User, moment: datetime) -> datetime:
    zone = ZoneInfo(user.timezone) if user.timezone else UTC
    return moment.replace(tzinfo=UTC).astimezone(zone)


def drying(day: WeatherDay | None) -> float | None:
    """How many usual days this day counts for. None if we don't know."""
    if day is None or day.evaporation is None:
        return None
    if day.high is not None and day.high <= 0:
        return 0.0  # frozen soil doesn't dry, and must not be watered either
    return min(FASTEST, max(SLOWEST, day.evaporation / USUAL_EVAPORATION))


def soaking(day: WeatherDay | None) -> float:
    """Which part of a watering the rain of this day was good for."""
    rain = (day and day.rain) or 0
    return min(1.0, rain / FULL_RAIN) if rain >= DRIZZLE else 0.0


def next_due(
    user: User,
    base: datetime,
    share: Callable[[WeatherDay | None, date], float],
    in_the_rain: bool,
    now: datetime,
) -> tuple[datetime, date | None]:
    """When a pot that was watered at `base` is dry, and the last day on which
    rain did (most of) the watering.

    `share` says which part of the interval a day uses up. Days are gone
    through one by one: each dries the soil a bit, and rain makes it wet again.
    That includes rain after the pot was dry already, so a task that is due
    goes away again once it has rained enough.

    Rain in the forecast for today counts right away. If it doesn't come, the
    next refresh puts the task back.
    """
    weather = {day.day: day for day in user.weather}
    today = local(user, now).date()
    due = rained_on = None
    dry, count = 0.0, 0
    while True:
        start = base + timedelta(days=count)
        date_there = local(user, start).date()
        day = weather.get(date_there)
        if in_the_rain and (rain := soaking(day)):
            dry = max(0.0, dry - rain)
            if rain >= 0.5 and count and date_there <= today:
                rained_on = date_there
        dry = min(1.0, dry + share(day, date_there))
        count += 1
        if dry < 1 - 1e-9:
            due = None
        elif due is None:
            due = base + timedelta(days=count)
        if due and date_there >= today:
            return due, rained_on


# ── Warnings ─────────────────────────────────────────────────────────────────


def coldest_for(plant: Plant) -> int:
    known = house_plants.advice_for(plant.species)
    return known.coldest if known else FROST


def _outside(user: User) -> list[Plant]:
    return [plant for plant in user.plants if plant.outdoors]


def _day(user: User, day: date) -> WeatherDay | None:
    return next((d for d in user.weather if d.day == day), None)


def _night(user: User, now: datetime) -> date:
    """The day on which the coming (or current) night ends."""
    there = local(user, now)
    return there.date() + timedelta(days=there.hour >= 6)


def cold_tonight(
    user: User, now: datetime, only_new: bool = False
) -> tuple[float, list[Plant]] | None:
    """How cold it gets, and the plants outside that don't cope with that.

    With `only_new` without those for which last night was too cold already, so
    nobody gets the same message every day of a cold week.
    """
    tonight = _night(user, now)
    day, before = (_day(user, tonight - timedelta(days=n)) for n in (0, 1))
    if not day or day.low is None:
        return None
    last_low = before.low if only_new and before else None
    plants = [
        plant
        for plant in _outside(user)
        if day.low <= coldest_for(plant)
        and (last_low is None or last_low > coldest_for(plant))
    ]
    return (day.low, plants) if plants else None


def _degrees(celsius: float) -> str:
    return f"{round(celsius)} °C ({round(celsius * 9 / 5 + 32)} °F)"


def cold_message(low: float, plants: list[Plant]) -> tuple[str, str]:
    """The title and text of the notification about it."""
    names = [plant.name for plant in plants]
    listed = ", ".join(names[:5])
    if len(names) > 5:
        listed += f" and {len(names) - 5} more"
    return f"🥶 Cold night coming, {_degrees(low)}", f"Bring in or cover: {listed}"


def today(user: User, now: datetime) -> WeatherDay | None:
    """Today's weather, if that is of any use to them."""
    if not user.place or not _outside(user):
        return None
    return _day(user, local(user, now).date())
