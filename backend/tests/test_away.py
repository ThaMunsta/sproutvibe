"""Going away: what to water before a trip, and when a plant sitter has to come."""

from datetime import date, datetime, timedelta

import pytest

NOW = datetime(2027, 7, 10, 12)


@pytest.fixture()
def at(monkeypatch):
    def _at(moment):
        monkeypatch.setattr("routes.away.utcnow", lambda: moment)

    _at(NOW)
    return _at


@pytest.fixture()
def add(client, auth_headers, at):
    """Add a plant that is watered every so many days, last on `done`."""

    def _add(name, days=7, done=NOW, headers=auth_headers, task=None, **plant):
        r = client.post("/plants/", json={"name": name} | plant, headers=headers)
        assert r.status_code == 201, r.text
        if days:
            r = client.post(
                f"/plants/{r.json()['id']}/schedules/",
                json={"frequency_days": days, "last_done_at": done.isoformat()}
                | (task or {}),
                headers=headers,
            )
            assert r.status_code == 201, r.text

    return _add


@pytest.fixture()
def away(client, auth_headers):
    """The plan with names for ids: (before, {day: plants}), or the whole answer."""

    def _away(leave, back, headers=auth_headers, whole=False, **params):
        r = client.get(
            "/away",
            params={"leave": leave, "back": back} | params,
            headers=headers,
        )
        assert r.status_code == 200, r.text
        found = r.json()
        if whole:
            return found
        names = {plant["id"]: plant["name"] for plant in found["plants"]}
        return [names[i] for i in found["before"]], {
            visit["day"][5:]: [names[i] for i in visit["plant_ids"]]
            for visit in found["visits"]
        }

    return _away


# ── When ─────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "watered,before,visits",
    [
        # Due on the 17th, too early to do on the 12th
        (10, False, ["07-17", "07-24"]),
        # Due on the 14th, so more than halfway on the 12th. Then the 19th, and
        # the 26th is for whoever is back.
        (7, True, ["07-19"]),
        # Due on the day itself
        (5, True, ["07-19"]),
        # Overdue: that gets done today, not on the 12th
        (1, False, ["07-17", "07-24"]),
    ],
)
def test_one_plant(add, away, watered, before, visits):
    add("Fern", done=datetime(2027, 7, watered, 12))
    found_before, found_visits = away("2027-07-12", "2027-07-26")
    assert (found_before, list(found_visits)) == (["Fern"] if before else [], visits)


def test_a_trip_far_ahead_expects_you_to_keep_up_until_then(add, away):
    add("Fern")  # 17, 24, 31 July, 7 August
    assert away("2027-08-08", "2027-08-20") == ([], {"08-14": ["Fern"]})


def test_nothing_to_do_on_a_short_trip(add, away):
    add("Fern")
    assert away("2027-07-12", "2027-07-17") == ([], {})


def test_saves_visits_by_watering_what_is_nearly_due(add, away):
    add("Fern", days=7)  # the 17th
    add("Ivy", days=8)  # the 18th, a day early does no harm
    add("Monty", days=10)  # the 20th, that would be too early
    add("Cactus", days=30)
    before, visits = away("2027-07-11", "2027-07-24")
    assert (before, visits) == ([], {"07-17": ["Fern", "Ivy"], "07-20": ["Monty"]})


def test_never_later_than_due(add, away):
    intervals = [1, 2, 3, 5, 7, 10, 14, 21, 30]
    for days in intervals:
        add(f"Every {days}", days=days, done=NOW - timedelta(days=days // 3))
    leave, back = date(2027, 7, 13), date(2027, 9, 20)
    before, visits = away(leave.isoformat(), back.isoformat())
    for days in intervals[1:]:
        name = f"Every {days}"
        watered = [leave] if name in before else []
        watered += [
            date.fromisoformat(f"2027-{d}") for d in visits if name in visits[d]
        ]
        gaps = [b - a for a, b in zip(watered, [*watered[1:], back], strict=True)]
        assert max(gaps) <= timedelta(days=days), name
    assert len(visits) == (back - leave).days - 1  # one of them needs it every day


def test_knows_which_day_it_is_there(add, away, at):
    at(datetime(2027, 7, 10, 23, 30))
    add("Fern", done=datetime(2027, 7, 10, 23, 30))
    assert list(away("2027-07-11", "2027-07-19")[1]) == ["07-17"]
    assert list(away("2027-07-11", "2027-07-19", timezone="Asia/Tokyo")[1]) == ["07-18"]
    # A timezone we don't know is no reason to fail
    assert list(away("2027-07-11", "2027-07-19", timezone="Mars/Base")[1]) == ["07-17"]


# ── What ─────────────────────────────────────────────────────────────────────


def test_only_asks_for_water(add, away):
    add("Fern", days=0)
    add("Ivy", days=3, task={"task_type": "fertilize"})
    add("Monty")
    found = away("2027-07-11", "2027-07-20", whole=True)
    names = {plant["id"]: plant["name"] for plant in found["plants"]}
    assert [names[i] for i in found["no_schedule"]] == ["Fern", "Ivy"]
    assert [[names[i] for i in v["plant_ids"]] for v in found["visits"]] == [["Monty"]]


def test_says_how(add, away):
    add("Fern", task={"notes": "A cup of water"})
    add("Ivy")
    found = away("2027-07-11", "2027-07-20", whole=True)
    how = {plant["name"]: plant["how"] for plant in found["plants"]}
    assert how == {"Fern": "A cup of water", "Ivy": None}


def test_lists_a_plant_with_two_schedules_once(client, add, away, auth_headers):
    add("Fern")
    client.post(
        "/plants/1/schedules/", json={"frequency_days": 7}, headers=auth_headers
    )
    assert away("2027-07-11", "2027-07-20") == ([], {"07-17": ["Fern"]})


def test_only_your_own_plants(client, add, away, db):
    from core.security import create_access_token
    from models.user import User

    add("Fern")
    sam = User(name="Sam", email="sam@example.com", hashed_password="x")
    db.add(sam)
    db.commit()
    headers = {"Authorization": f"Bearer {create_access_token({'sub': str(sam.id)})}"}
    trip = {"leave": "2027-07-11", "back": "2027-07-20"}
    assert away(**trip, headers=headers, whole=True)["plants"] == []
    assert client.get("/away", params=trip).status_code in (401, 403)


def test_changes_nothing(client, add, away, auth_headers):
    add("Fern", done=datetime(2027, 7, 1, 12))
    before = client.get("/plants/1/schedules/", headers=auth_headers).json()
    away("2027-07-12", "2027-08-12")
    assert client.get("/plants/1/schedules/", headers=auth_headers).json() == before


@pytest.mark.parametrize(
    "leave,back,problem",
    [
        ("2027-07-09", "2027-07-20", "already passed"),
        ("2027-07-12", "2027-07-12", "back after"),
        ("2027-07-12", "2027-07-11", "back after"),
        ("2027-07-12", "2028-03-01", "too far ahead"),
        ("2029-07-12", "2029-07-20", "too far ahead"),
    ],
)
def test_impossible_trips(client, at, auth_headers, leave, back, problem):
    r = client.get("/away", params={"leave": leave, "back": back}, headers=auth_headers)
    assert r.status_code == 422
    assert problem in r.json()["detail"]
