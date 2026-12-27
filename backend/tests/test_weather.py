"""Plants outside: rain, heat and cold nights."""

import asyncio
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest

import main
from core import weather
from core.security import create_access_token
from core.weather import _fetch as real_fetch
from models.push_subscription import PushSubscription
from models.user import User
from models.watering import CareSchedule
from models.weather import WeatherDay

JULY = datetime(2027, 7, 10, 12)
JANUARY = datetime(2027, 1, 10, 12)
USUAL = {"high": 24.0, "low": 14.0, "rain": 0.0, "evaporation": 4.0}
TOMATO, FERN = "Solanum lycopersicum", "Nephrolepis exaltata"


@pytest.fixture()
def at(monkeypatch):
    def _at(moment):
        class Clock(datetime):
            @classmethod
            def utcnow(cls):
                return moment

        for name in (
            *("core.weather", "models.watering"),
            *("routes.watering", "routes.weather"),
        ):
            monkeypatch.setattr(f"{name}.datetime", Clock)
        _at.clock = Clock
        return moment

    _at(JULY)
    return _at


@pytest.fixture()
def person(db):
    """Add an account."""

    def _person(name):
        user = User(name=name, email=f"{name}@example.com", hashed_password="x")
        db.add(user)
        db.commit()
        token = create_access_token({"sub": str(user.id)})
        user.headers = {"Authorization": f"Bearer {token}"}
        return user

    return _person


@pytest.fixture()
def alex(person, db, at):
    alex = person("Alex")
    weather.set_place(db, alex, "Berlin, Germany", 52.5244, 13.4105)
    db.commit()
    return alex


@pytest.fixture()
def sky(db):
    """Set the weather from a day on, as {day: changes to a usual summer day}."""

    def _sky(user, changes=None, start=JULY, days=20, zone="UTC"):
        weather._store(
            db,
            user,
            zone,
            [
                {"day": (start + timedelta(days=n)).date()}
                | USUAL
                | (changes or {}).get(n, {})
                for n in range(days)
            ],
        )

    return _sky


@pytest.fixture()
def task(client):
    """Add a plant with one task that was just done."""

    def _task(user, outdoors="open", species=TOMATO, done=JULY, name="Tom", **values):
        r = client.post(
            "/plants/",
            json={"name": name, "species": species, "outdoors": outdoors},
            headers=user.headers,
        )
        assert r.status_code == 201, r.text
        url = f"/plants/{r.json()['id']}/schedules/"
        r = client.post(
            url,
            json={"frequency_days": 3, "last_done_at": done.isoformat()} | values,
            headers=user.headers,
        )
        assert r.status_code == 201, r.text
        return r.json() | {"url": f"{url}{r.json()['id']}"}

    return _task


@pytest.fixture()
def show(client):
    def _show(user, schedule):
        url = schedule["url"].rsplit("/", 1)[0] + "/"
        return client.get(url, headers=user.headers).json()[0]

    return _show


def days_until_due(schedule, start=JULY):
    return (datetime.fromisoformat(schedule["next_due_at"]) - start).days


# ── What it does to a pot ────────────────────────────────────────────────────

HEAT, COOL = {"evaporation": 8.0}, {"evaporation": 1.0}
SHOWER, DRIZZLE, HALF = {"rain": 14.0}, {"rain": 1.5}, {"rain": 5.0}


@pytest.mark.parametrize(
    "every,outdoors,changes,expected",
    [
        (3, "open", {}, 3),
        # Hot days count double, cool ones for a quarter
        (4, "open", {n: HEAT for n in range(9)}, 2),
        (2, "open", {n: COOL for n in range(9)}, 8),
        (4, "open", {0: HEAT}, 3),
        # Never quicker or slower than that, whatever the weather does
        (4, "open", {n: {"evaporation": 40.0} for n in range(9)}, 2),
        (2, "open", {n: {"evaporation": 0.0} for n in range(9)}, 8),
        # Rain starts it over, half of that sets it back halfway
        (3, "open", {2: SHOWER}, 5),
        (4, "open", {2: HALF}, 6),
        (3, "open", {2: DRIZZLE}, 3),
        (3, "open", {0: SHOWER}, 3),
        # Under a roof only the heat matters, and inside nothing does
        (3, "covered", {2: SHOWER}, 3),
        (4, "covered", {n: HEAT for n in range(9)}, 2),
        (4, None, {n: HEAT | SHOWER for n in range(9)}, 4),
        # Frozen soil doesn't dry
        (3, "open", {0: {"high": -2.0}, 1: {"high": -1.0}}, 5),
        # A gap in what the service sent is a usual day
        (3, "open", {n: dict.fromkeys(USUAL) for n in range(9)}, 3),
    ],
)
def test_when_a_pot_is_dry(alex, sky, task, every, outdoors, changes, expected):
    sky(alex, changes)
    water = task(alex, outdoors, frequency_days=every)
    assert days_until_due(water) == expected
    assert water["follows_weather"] == bool(outdoors)


def test_beyond_the_forecast_days_are_usual(alex, sky, task):
    sky(alex, {n: HEAT for n in range(3)}, days=3)
    assert days_until_due(task(alex, frequency_days=10)) == 7


def test_only_watering_follows_the_weather(alex, sky, task):
    sky(alex, {n: HEAT | SHOWER for n in range(9)})
    feed = task(alex, task_type="fertilize", frequency_days=14)
    assert (days_until_due(feed), feed["follows_weather"]) == (14, False)


def test_rain_takes_a_task_off_the_list(client, alex, sky, task, show, at):
    def due():
        return len(client.get("/schedules/due", headers=alex.headers).json())

    sky(alex)
    water = task(alex)
    at(JULY + timedelta(days=5))
    assert due() == 1
    sky(alex, {5: SHOWER})
    assert due() == 0
    after = show(alex, water)
    assert (after["rained_on"], days_until_due(after)) == ("2027-07-15", 8)
    # It was in the forecast, but it didn't come
    sky(alex)
    assert due() == 1
    assert show(alex, water)["rained_on"] is None
    assert days_until_due(show(alex, water)) == 3


def test_rain_tomorrow_is_no_reason_to_wait(alex, sky, task, show, at):
    sky(alex)
    water = task(alex)
    at(JULY + timedelta(days=3))
    sky(alex, {4: SHOWER})
    assert days_until_due(show(alex, water)) == 3


def test_days_are_those_of_the_place_itself(alex, sky, task):
    # Watered at noon UTC, when it is the 11th already in Kiritimati (UTC+14)
    sky(alex, {0: HEAT}, zone="Pacific/Kiritimati")
    assert days_until_due(task(alex, frequency_days=4)) == 4
    sky(alex, {1: HEAT}, zone="Pacific/Kiritimati")
    assert days_until_due(task(alex, frequency_days=4)) == 3


def test_without_a_place_nothing_changes(client, person, task, at):
    sam = person("Sam")
    water = task(sam)
    assert (days_until_due(water), water["follows_weather"]) == (3, False)
    assert water["rained_on"] is None
    assert client.get("/weather", headers=sam.headers).json() is None


def test_moving_a_plant_in_or_out(client, alex, sky, task, show):
    sky(alex, {2: SHOWER})
    water = task(alex, outdoors=None)
    plant = water["url"].split("/schedules")[0]

    def move(outdoors):
        r = client.patch(plant, json={"outdoors": outdoors}, headers=alex.headers)
        return r.status_code, days_until_due(show(alex, water))

    assert days_until_due(water) == 3
    assert move("open") == (200, 5)
    assert move("covered") == (200, 3)
    assert move("open") == (200, 5)
    assert move(None) == (200, 3)
    assert move("roof")[0] == 422
    # Leaving it out changes nothing
    move("open")
    client.patch(plant, json={"name": "Tim"}, headers=alex.headers)
    assert client.get(plant, headers=alex.headers).json()["outdoors"] == "open"


# ── Together with winter mode ────────────────────────────────────────────────


def test_the_weather_is_better_than_winter_mode(client, db, alex, sky, task, show, at):
    at(JANUARY)
    alex.winter = "north"
    sky(alex, start=JANUARY)
    water = task(alex, done=JANUARY)
    # A mild spell: no longer interval just because it is January
    assert days_until_due(water, JANUARY) == 3

    def choose(days):
        r = client.patch(water["url"], json={"winter_days": days}, headers=alex.headers)
        return r.json()

    # But somebody's own choice is
    assert days_until_due(choose(10), JANUARY) == 10
    paused = choose(0)
    assert paused["paused_until"] == "2027-03-01"
    # Without weather the season is all we have
    choose(None)
    db.query(WeatherDay).delete()
    db.expire_all()
    db.query(CareSchedule).one().reschedule()
    db.commit()
    assert days_until_due(show(alex, water), JANUARY) == 6


# ── Still wet ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "changes,suggested",
    [
        ({}, 5),
        # Five days that count for ten
        ({n: HEAT for n in range(9)}, 10),
        # Cool days take longer anyway, that says nothing about the interval
        ({n: COOL for n in range(9)}, None),
        # And neither does a pot that was rained on
        ({3: {"rain": 3.0}}, None),
    ],
)
def test_still_wet_allows_for_the_weather(
    client, db, alex, sky, task, at, changes, suggested
):
    sky(alex, changes)
    water = task(alex)
    at(JULY + timedelta(days=4))
    client.post(water["url"] + "/snooze", json={"days": 1}, headers=alex.headers)
    # Postponing never brings a task closer, so pretend it was due by now
    now = at(JULY + timedelta(days=5))
    db.query(CareSchedule).update({"snoozed_until": now})
    db.commit()
    done = client.post(water["url"] + "/done", headers=alex.headers).json()
    assert done["suggested_frequency_days"] == suggested
    assert (done["current_days"], done["in_winter"]) == (3, False)


# ── Getting the weather ──────────────────────────────────────────────────────


@pytest.fixture()
def service(monkeypatch):
    """The weather service, which notes what it was asked."""
    asked = []

    def answer(url, **params):
        asked.append(params)
        if answer.error:
            raise answer.error
        if "name" in params:
            return answer.places
        first = JULY.date() - timedelta(days=params["past_days"])
        count = params["past_days"] + params["forecast_days"]
        days = [(first + timedelta(days=n)).isoformat() for n in range(count)]
        return {
            "timezone": "Europe/Berlin",
            "daily": {"time": days}
            | {field: [USUAL[k]] * count for k, field in weather.FIELDS.items()},
        }

    answer.error = None
    answer.asked = asked
    answer.places = {}
    monkeypatch.setattr("core.weather._get", answer)
    return answer


def _offline():
    request = httpx.Request("GET", "https://weather.test/?latitude=52.5")
    return httpx.HTTPStatusError(
        "no", request=request, response=httpx.Response(503, request=request)
    )


def test_choosing_where_you_live(client, db, person, task, service, at):
    alex = person("Alex")
    water = task(alex)
    assert client.get("/weather/place", headers=alex.headers).json()["name"] is None

    service.places = {
        "results": [
            {
                **{"name": "Berlin", "admin1": "Land Berlin", "country": "Germany"},
                **{"latitude": 52.52437, "longitude": 13.41053, "population": 3},
            },
            {
                "name": "Singapore",
                "country": "Singapore",
                "latitude": 1,
                "longitude": 2,
            },
        ]
    }
    r = client.get("/weather/places?q=ber", headers=alex.headers)
    assert [p["name"] for p in r.json()] == [
        "Berlin, Land Berlin, Germany",
        "Singapore",
    ]
    berlin = r.json()[0]
    assert client.get("/weather/places?q=b", headers=alex.headers).status_code == 422

    r = client.put("/weather/place", json=berlin, headers=alex.headers)
    assert r.json()["name"] == berlin["name"]
    assert r.json()["updated_at"]
    assert client.get("/weather/place", headers=alex.headers).json() == r.json()
    # Only roughly where it is, and nothing about who asks
    asked = service.asked[-1]
    assert (asked["latitude"], asked["longitude"]) == (52.5, 13.4)
    assert "Alex" not in str(service.asked)
    assert db.query(WeatherDay).count() == 38
    schedules = water["url"].rsplit("/", 1)[0] + "/"
    assert client.get(schedules, headers=alex.headers).json()[0]["follows_weather"]

    # Only for this account
    sam = person("Sam")
    r = client.get("/weather/place", headers=sam.headers)
    assert r.json() == {"name": None, "updated_at": None}
    assert client.get("/weather/places?q=ber").status_code == 401
    wrong = berlin | {"latitude": 91}
    r = client.put("/weather/place", json=wrong, headers=alex.headers)
    assert r.status_code == 422

    r = client.delete("/weather/place", headers=alex.headers)
    assert r.json() == {"name": None, "updated_at": None}
    assert db.query(WeatherDay).count() == 0


def test_when_the_service_is_down(client, db, person, service, task, at, caplog):
    alex = person("Alex")
    water = task(alex)
    service.error = _offline()
    r = client.get("/weather/places?q=berlin", headers=alex.headers)
    assert r.status_code == 502
    place = {"name": "Berlin", "latitude": 52.5, "longitude": 13.4}
    r = client.put("/weather/place", json=place, headers=alex.headers)
    assert (r.status_code, r.json()["name"]) == (200, "Berlin")
    assert r.json()["updated_at"] is None
    # The place is not for the log
    assert "Weather lookup failed: 503" in caplog.text
    assert "52.5" not in caplog.text

    # It is tried again later, and what is there is kept when it fails after that
    service.error = None
    weather.refresh_all(db)
    assert db.query(WeatherDay).count() == 38
    service.error = _offline()
    at(JULY + timedelta(hours=5))
    weather.refresh_all(db)
    assert db.query(WeatherDay).count() == 38
    schedules = water["url"].rsplit("/", 1)[0] + "/"
    assert client.get(schedules, headers=alex.headers).status_code == 200


@pytest.mark.parametrize(
    "answer",
    [
        {},
        {"error": True},
        {"timezone": "Europe/Berlin", "daily": {"time": ["2027-07-10"]}},
        {"timezone": "Nowhere/Land", "daily": {"time": []}},
        {"timezone": None, "daily": None},
    ],
)
def test_an_answer_that_makes_no_sense(monkeypatch, answer):
    monkeypatch.setattr("core.weather._get", lambda url, **params: answer)
    assert real_fetch(52.5, 13.4) is None


def test_neighbours_share_a_request_and_nobody_asks_too_often(db, person, service, at):
    for name, place in (("Alex", 52.52), ("Sam", 52.49), ("Ann", 48.1), ("Bob", None)):
        user = person(name)
        if place:
            weather.set_place(db, user, name, place, 13.4)
    db.commit()
    weather.refresh_all(db)
    assert sorted(a["latitude"] for a in service.asked) == [48.1, 52.5]
    weather.refresh_all(db)
    assert len(service.asked) == 2
    at(JULY + timedelta(hours=3))
    weather.refresh_all(db)
    assert len(service.asked) == 4
    assert db.query(WeatherDay).count() == 3 * 38


def test_old_weather_is_kept_for_a_while(db, alex, service):
    def add(days_ago):
        day = JULY.date() - timedelta(days=days_ago)
        db.add(WeatherDay(user_id=alex.id, day=day, **USUAL))

    for days_ago in (0, 60, 200):
        add(days_ago)
    db.commit()
    weather.refresh_all(db)
    days = [day for (day,) in db.query(WeatherDay.day)]
    assert len(days) == len(set(days)) == 38 + 1
    assert min(days) == JULY.date() - timedelta(days=60)


def test_the_weather_goes_with_the_account(db, alex, sky):
    sky(alex)
    db.delete(alex)
    db.commit()
    assert db.query(WeatherDay).count() == 0


# ── Warnings ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "species,low,warned",
    [
        (TOMATO, 7, True),
        (TOMATO, 7.5, False),
        ("Monstera deliciosa", 10, True),  # a house plant on its summer holiday
        ("Rosa gallica", 0, False),
        ("Aloe vera", 5, True),
        ("Something unknown", 2, True),
        ("Something unknown", 3, False),
        (None, -4, True),
    ],
)
def test_which_nights_are_too_cold(client, alex, sky, task, species, low, warned):
    # The low of a day comes just before sunrise: tonight's is that of tomorrow
    sky(alex, {0: {"low": -20.0}, 1: {"low": low}})
    task(alex, species=species, outdoors="covered", name="Out")
    task(alex, species=species, outdoors=None, name="In")
    today = client.get("/weather", headers=alex.headers).json()
    assert [p["name"] for p in today["too_cold_for"]] == ["Out"] * warned
    assert today["low_tonight"] == (low if warned else None)


def test_after_midnight_tonight_is_still_this_night(db, alex, sky, task):
    sky(alex, {1: {"low": 1.0}})
    task(alex)
    for hour, cold in ((-10, False), (0, True), (11, True), (17, True), (19, False)):
        now = JULY + timedelta(hours=hour)
        assert bool(weather.cold_tonight(alex, now)) == cold, hour


def test_todays_weather(client, alex, sky, task, person):
    sky(alex, {0: {"high": 33.6, "rain": 2.5}})
    url = "/weather"
    assert client.get(url, headers=alex.headers).json() is None  # nothing outside
    task(alex)
    today = client.get(url, headers=alex.headers).json()
    assert (today["high"], today["rain"], today["is_hot"]) == (33.6, 2.5, True)
    assert today["place"] == "Berlin, Germany"
    sky(alex)
    assert client.get(url, headers=alex.headers).json()["is_hot"] is False
    assert client.get(url, headers=person("Ann").headers).json() is None
    assert client.get(url).status_code == 401


@pytest.fixture()
def reminders(db, at, monkeypatch):
    sent = []
    monkeypatch.setattr(
        "routes.notifications.send_push",
        lambda sub, title, body: sent.append((sub.user_id, title, body)),
    )

    class Session:
        def __getattr__(self, name):
            return (lambda: None) if name == "close" else getattr(db, name)

    monkeypatch.setattr(main, "SessionLocal", Session)

    def run():
        sent.clear()
        with monkeypatch.context() as m:
            m.setattr("datetime.datetime", at.clock)  # main imports it when it runs
            asyncio.run(main.send_due_notifications())
        return list(sent)

    return run


def _phone(db, user):
    db.add(
        PushSubscription(
            user_id=user.id, endpoint=f"https://push/{user.id}", p256dh="k", auth="a"
        )
    )
    db.commit()


MORNING = JULY.replace(hour=8)  # when reminders go out unless you change it


def test_you_hear_about_a_cold_night_once(db, alex, person, sky, task, at, reminders):
    for user in (alex, person("Ann")):
        _phone(db, user)
    cold = {"low": 1.4}
    sky(alex, {2: cold, 3: cold, 5: cold})
    # Nothing is due, so this is all there is to say
    task(alex, frequency_days=100)
    task(alex, frequency_days=100, name="Rosie", species="Rosa gallica")
    task(alex, frequency_days=100, name="Fern", species=FERN)

    def on(day):
        at(MORNING + timedelta(days=day))
        return reminders()

    title, body = "🥶 Cold night coming, 1 °C (35 °F)", "Bring in or cover: Tom, Fern"
    assert on(0) == []
    assert on(1) == [(alex.id, title, body)]
    assert on(2) == []  # they know
    assert on(3) == []
    assert len(on(4)) == 1  # a new cold spell


def test_a_cold_night_comes_on_top_of_what_is_due(db, alex, sky, task, at, reminders):
    _phone(db, alex)
    sky(alex, {4: {"low": 0.0}})
    task(alex)
    at(MORNING + timedelta(days=3))
    messages = [(title, body) for _, title, body in reminders()]
    assert messages[0][0] == "🥶 Cold night coming, 0 °C (32 °F)"
    assert messages[1][1] == "water your Tom"


def test_a_long_list_of_plants_is_cut_short():
    plants = [SimpleNamespace(name=f"P{n}") for n in range(7)]
    title, body = weather.cold_message(-3.2, plants)
    assert title.endswith("-3 °C (26 °F)")
    assert body == "Bring in or cover: P0, P1, P2, P3, P4 and 2 more"


def test_the_hourly_job(db, alex, service, reminders):
    main.refresh_weather()
    assert db.query(User).filter(User.weather_at.isnot(None)).count() == 1
    assert date(2027, 7, 10) in [day for (day,) in db.query(WeatherDay.day)]
