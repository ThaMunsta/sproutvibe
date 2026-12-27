"""Winter mode: less water, no feeding, and back to normal in spring."""

import asyncio
from datetime import date, datetime, timedelta

import pytest

import main
from core import seasons

JANUARY = datetime(2027, 1, 10, 12)
JULY = datetime(2027, 7, 10, 12)


@pytest.fixture()
def at(monkeypatch):
    def _at(moment):
        class Clock(datetime):
            @classmethod
            def utcnow(cls):
                return moment

        for name in ("models.watering", "routes.watering"):
            monkeypatch.setattr(f"{name}.datetime", Clock)
        return Clock

    _at(JANUARY)
    return _at


@pytest.fixture()
def winter(client, auth_headers):
    """Choose when it is winter. North, unless a test chooses something else."""

    def _winter(choice):
        r = client.put("/auth/me", json={"winter": choice}, headers=auth_headers)
        assert r.status_code == 200, r.text
        return r.json()

    _winter("north")
    return _winter


@pytest.fixture()
def task(client, auth_headers, at, winter):
    """Add a plant with one task, last done right now unless told otherwise."""

    def _task(done=JANUARY, species=None, **values):
        plant = client.post(
            "/plants/", json={"name": "Fern", "species": species}, headers=auth_headers
        ).json()
        r = client.post(
            f"/plants/{plant['id']}/schedules/",
            json={"frequency_days": 7, "last_done_at": done.isoformat()} | values,
            headers=auth_headers,
        )
        assert r.status_code == 201, r.text
        return r.json() | {"url": f"/plants/{plant['id']}/schedules/{r.json()['id']}"}

    return _task


def due(schedule):
    return datetime.fromisoformat(schedule["next_due_at"])


def current(client, headers, schedule):
    all_of_them = client.get(schedule["url"].rsplit("/", 1)[0] + "/", headers=headers)
    return all_of_them.json()[0]


# ── The calendar ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "done,days,winter_days,winter,expected",
    [
        # Entirely in or out of winter
        (datetime(2027, 1, 10), 7, 9, "north", datetime(2027, 1, 19)),
        (datetime(2027, 7, 10), 7, 9, "north", datetime(2027, 7, 17)),
        (datetime(2027, 7, 10), 7, 9, "south", datetime(2027, 7, 19)),
        (datetime(2027, 1, 10), 7, 9, "south", datetime(2027, 1, 17)),
        (datetime(2027, 1, 10), 7, 9, "off", datetime(2027, 1, 17)),
        (datetime(2027, 1, 10), 7, 9, None, datetime(2027, 1, 17)),
        # Halfway through the 14 days when winter starts, so half of 28 is left
        (datetime(2026, 10, 25), 14, 28, "north", datetime(2026, 11, 15)),
        # Halfway through the 28 days when it ends, so half of 14 is left
        (datetime(2027, 2, 15), 14, 28, "north", datetime(2027, 3, 8)),
        # Paused: 11 of 30 days before winter, the other 19 after it
        (datetime(2026, 10, 21), 30, 0, "north", datetime(2027, 3, 20)),
        # Due just before it starts, so not touched
        (datetime(2026, 10, 25), 7, 0, "north", datetime(2026, 11, 1)),
        # Somebody who wants more in winter, because of the heating
        (datetime(2027, 1, 10), 7, 5, "north", datetime(2027, 1, 15)),
    ],
)
def test_due_dates_across_the_seasons(done, days, winter_days, winter, expected):
    assert seasons.due_at(done, days, winter_days, winter) == expected


def test_the_time_of_day_stays():
    done = datetime(2027, 1, 10, 17, 45)
    assert seasons.due_at(done, 7, 9, "north") == done + timedelta(days=9)


def test_the_longest_interval_is_no_trouble():
    done = datetime(2027, 1, 10)
    assert seasons.due_at(done, 3650, 0, "north").year == 2041
    assert seasons.due_at(done, 3650, 3650, "north") == done + timedelta(days=3650)


@pytest.mark.parametrize(
    "winter,day,end",
    [
        ("north", date(2026, 11, 1), date(2027, 3, 1)),
        ("north", date(2027, 2, 28), date(2027, 3, 1)),
        ("south", date(2027, 5, 1), date(2027, 9, 1)),
    ],
)
def test_when_winter_ends(winter, day, end):
    assert seasons.is_winter(winter, day)
    assert seasons.winter_end(winter, day) == end


@pytest.mark.parametrize(
    "task_type,days,species,expected",
    [
        ("water", 14, "Dracaena trifasciata", 28),  # a snake plant wants it dry
        ("water", 14, "Sansevieria trifasciata", 28),  # also by its older name
        ("water", 7, "Monstera deliciosa", 11),
        ("water", 4, "Nephrolepis exaltata", 4),  # a fern never wants to be dry
        ("water", 7, "Something unknown", 9),
        ("water", 7, None, 9),
        ("water", 1, None, 1),
        ("fertilize", 30, "Monstera deliciosa", 0),
        ("fertilize", 30, None, 0),
        # They grow or bloom in winter
        ("water", 5, "Cyclamen persicum", 5),
        ("fertilize", 30, "Cyclamen persicum", 30),
        ("water", 7, "Schlumbergera buckleyi", 7),
        ("fertilize", 30, "Schlumbergera buckleyi", 0),
        ("mist", 3, None, 3),
        ("repot", 365, None, 365),
    ],
)
def test_what_suits_a_plant_in_winter(task_type, days, species, expected):
    assert seasons.usual_winter_days(task_type, days, species) == expected


# ── Tasks ────────────────────────────────────────────────────────────────────


def test_watering_takes_longer_to_come_round(client, auth_headers, task, at):
    water = task()
    assert (water["frequency_days"], water["auto_winter_days"]) == (7, 9)
    assert due(water) == JANUARY + timedelta(days=9)
    at(JANUARY + timedelta(days=9))
    done = client.post(water["url"] + "/done", headers=auth_headers).json()
    assert due(done) == JANUARY + timedelta(days=18)
    at(JULY)
    done = client.post(water["url"] + "/done", headers=auth_headers).json()
    assert due(done) == JULY + timedelta(days=7)


def test_feeding_waits_until_spring(client, auth_headers, task, at):
    def seen():
        return [
            len(client.get(f"/schedules/{page}", headers=auth_headers).json())
            for page in ("due", "summary")
        ]

    # It was already due before winter, and nobody did it.
    feed = task(done=datetime(2026, 9, 1), task_type="fertilize")
    assert due(feed) == datetime(2026, 9, 8)
    assert feed["paused_until"] == "2027-03-01"
    assert seen() == [0, 0]
    at(datetime(2027, 3, 1, 12))
    assert current(client, auth_headers, feed)["paused_until"] is None
    assert seen() == [1, 1]


def test_no_reminders_while_it_is_paused(db, task, at, monkeypatch):
    from models.push_subscription import PushSubscription
    from models.user import User

    task(done=datetime(2026, 9, 1), task_type="fertilize")
    user = db.query(User).one()
    db.add(PushSubscription(user_id=user.id, endpoint="e", p256dh="p", auth="a"))
    db.commit()
    sent = []
    monkeypatch.setattr(main, "SessionLocal", lambda: db)
    monkeypatch.setattr(
        "routes.notifications.send_push", lambda sub, title, body: sent.append(body)
    )

    def remind(now):
        clock = at(now)
        with monkeypatch.context() as m:
            m.setattr("datetime.datetime", clock)  # main imports it when it runs
            asyncio.run(main.send_due_notifications())

    remind(datetime(2027, 1, 10, 8))
    assert sent == []
    remind(datetime(2027, 3, 1, 8))
    assert sent == ["fertilize your Fern"]


def test_your_own_choice_for_winter_wins(client, auth_headers, task):
    water = task()

    def change(**values):
        r = client.patch(water["url"], json=values, headers=auth_headers)
        assert r.status_code == 200, r.text
        return r.json()

    assert due(change(winter_days=20)) == JANUARY + timedelta(days=20)
    paused = change(winter_days=0)
    assert paused["paused_until"] == "2027-03-01"
    assert due(paused) == datetime(2027, 3, 8, 12)
    # Something else changing leaves it alone, null is back to automatic
    assert change(notes="Sip")["winter_days"] == 0
    automatic = change(winter_days=None)
    assert (automatic["winter_days"], automatic["paused_until"]) == (None, None)
    assert due(automatic) == JANUARY + timedelta(days=9)
    bad = client.patch(water["url"], json={"winter_days": -1}, headers=auth_headers)
    assert bad.status_code == 422


def test_still_wet_suggests_an_interval_for_the_season(client, auth_headers, task, at):
    water = task()
    # Longer than the 7 days of the rest of the year, but not for winter
    for wait, suggested in ((9, None), (12, 12)):
        start = datetime(2027, 1, 10, 12)
        at(start)
        client.post(water["url"] + "/done", headers=auth_headers)
        at(start + timedelta(days=wait - 1))
        client.post(water["url"] + "/snooze", json={"days": 1}, headers=auth_headers)
        at(start + timedelta(days=wait))
        done = client.post(water["url"] + "/done", headers=auth_headers).json()
        assert done["suggested_frequency_days"] == suggested
        assert (done["current_days"], done["in_winter"]) == (9, True)


def test_still_wet_in_summer_is_about_the_usual_interval(
    client, auth_headers, task, at
):
    at(JULY)
    water = task(done=JULY)
    at(JULY + timedelta(days=7))
    client.post(water["url"] + "/snooze", json={"days": 2}, headers=auth_headers)
    at(JULY + timedelta(days=9))
    done = client.post(water["url"] + "/done", headers=auth_headers).json()
    assert done["suggested_frequency_days"] == 9
    assert (done["current_days"], done["in_winter"]) == (7, False)


def test_a_corrected_species_changes_what_it_needs(client, auth_headers, task):
    water = task(frequency_days=14)
    assert due(water) == JANUARY + timedelta(days=18)
    plant = water["url"].split("/schedules")[0]
    client.patch(plant, json={"species": "Aloe vera"}, headers=auth_headers)
    assert due(current(client, auth_headers, water)) == JANUARY + timedelta(days=28)


# ── The setting ──────────────────────────────────────────────────────────────


def test_it_is_off_until_you_choose(client, auth_headers):
    assert client.get("/auth/me", headers=auth_headers).json()["winter"] == "off"


def test_the_setting_moves_due_dates_right_away(client, auth_headers, task, winter):
    water = task()
    assert winter("off")["winter"] == "off"
    after = current(client, auth_headers, water)
    assert after["auto_winter_days"] is None
    assert due(after) == JANUARY + timedelta(days=7)
    winter("north")
    assert due(current(client, auth_headers, water)) == JANUARY + timedelta(days=9)
    bad = client.put("/auth/me", json={"winter": "summer"}, headers=auth_headers)
    assert bad.status_code == 422
    # A new name has nothing to do with it, and the other way around
    renamed = client.put("/auth/me", json={"name": "Sam"}, headers=auth_headers).json()
    assert (renamed["name"], renamed["winter"]) == ("Sam", "north")
    assert winter("south")["name"] == "Sam"


def test_a_postponed_task_keeps_its_date(client, auth_headers, task, winter):
    water = task(done=JANUARY - timedelta(days=9))
    wet = client.post(
        water["url"] + "/snooze", json={"days": 2}, headers=auth_headers
    ).json()
    winter("off")
    assert current(client, auth_headers, water)["next_due_at"] == wet["next_due_at"]
