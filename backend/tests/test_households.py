"""Households: who shares which plants, and how people get in and out."""

import re
from datetime import datetime, timedelta

import pytest

import main
from core.households import create_invite
from models.household import Household
from models.plant import Plant
from models.push_subscription import PushSubscription
from models.user import User


@pytest.fixture(autouse=True)
def _clear_env(monkeypatch):
    monkeypatch.delenv("ALLOW_REGISTRATION", raising=False)
    monkeypatch.delenv("REGISTRATION_INVITE_CODE", raising=False)


@pytest.fixture()
def alex(person):
    return person("Alex")


@pytest.fixture()
def sam(person, alex):
    return person("Sam", household_of=alex)


@pytest.fixture()
def stranger(person):
    return person("Stranger")


@pytest.fixture()
def add_plant(client):
    def _add(user, name="Monstera"):
        plant = client.post("/plants/", json={"name": name}, headers=user.headers)
        assert plant.status_code == 201
        base = f"/plants/{plant.json()['id']}"
        long_ago = (datetime.utcnow() - timedelta(days=30)).isoformat()
        task = client.post(
            f"{base}/schedules/",
            json={"frequency_days": 7, "last_done_at": long_ago},
            headers=user.headers,
        ).json()
        entry = client.post(
            f"{base}/journal/",
            json={"title": "Hi", "health": "good"},
            headers=user.headers,
        ).json()
        return {"base": base, "id": plant.json()["id"], "task": task, "entry": entry}

    return _add


def _names(client, user):
    return [p["name"] for p in client.get("/plants/", headers=user.headers).json()]


def _invite(client, owner):
    r = client.post("/household/invites", headers=owner.headers)
    assert r.status_code == 201
    return r.json()["code"]


def _signup(client, email, code=None):
    return client.post(
        "/auth/register",
        json={
            "name": "New",
            "email": email,
            "password": "hunter2hunter2",
            "invite_code": code,
        },
    )


# ── Sharing and isolation ────────────────────────────────────────────────────


def test_household_members_share_everything_about_a_plant(client, alex, sam, add_plant):
    plant = add_plant(alex)
    base, task, entry = plant["base"], plant["task"]["id"], plant["entry"]["id"]
    assert _names(client, sam) == ["Monstera"]
    assert len(client.get("/schedules/due", headers=sam.headers).json()) == 1
    assert len(client.get("/schedules/summary", headers=sam.headers).json()) == 1
    assert len(client.get("/plants/health-summary", headers=sam.headers).json()) == 1
    assert (
        client.get(f"{base}/journal/{entry}", headers=sam.headers).json()["title"]
        == "Hi"
    )
    renamed = client.patch(base, json={"name": "Monty"}, headers=sam.headers)
    assert renamed.status_code == 200
    done = client.post(f"{base}/schedules/{task}/done", headers=sam.headers).json()
    assert done["last_done_by"] == "Sam"
    assert client.get("/schedules/due", headers=alex.headers).json() == []


def _plant_routes():
    return sorted(
        (method.upper(), path)
        for path, methods in main.app.openapi()["paths"].items()
        if "{plant_id}" in path
        for method in methods
    )


def test_the_isolation_test_below_knows_every_plant_route():
    # Fails when nothing is matched, e.g. after a rename of the path parameter.
    assert len(_plant_routes()) >= 16


@pytest.mark.parametrize("method,path", _plant_routes())
def test_outsiders_cannot_touch_a_plant(
    client, alex, stranger, add_plant, method, path
):
    # Picks up new routes by itself, so none can forget the household check.
    plant = add_plant(alex)
    url = path.format(
        plant_id=plant["id"],
        schedule_id=plant["task"]["id"],
        entry_id=plant["entry"]["id"],
    )
    if path.endswith("/photo"):
        kwargs = {"files": {"file": ("a.jpg", b"x")}}
    elif method in ("POST", "PATCH", "PUT"):
        kwargs = {"json": {"frequency_days": 3, "name": "Mine now"}}
    else:
        kwargs = {}
    r = client.request(method, url, headers=stranger.headers, **kwargs)
    assert r.status_code == 404, (method, path, r.text)
    # And it is still there, unchanged, for its own household.
    assert _names(client, alex) == ["Monstera"]


def test_outsiders_see_nothing_in_lists(client, alex, stranger, add_plant):
    add_plant(alex)
    for url in (
        "/plants/",
        "/plants/health-summary",
        "/schedules/due",
        "/schedules/summary",
    ):
        assert client.get(url, headers=stranger.headers).json() == [], url


def test_api_keys_stay_private_inside_a_household(client, alex, sam):
    secret = {"data": {"anthropic_api_key": "sk-ant-alex"}}
    client.put("/settings/", json=secret, headers=alex.headers)
    assert client.get("/settings/", headers=sam.headers).json() == {"data": {}}
    client.put(
        "/settings/",
        json={"data": {"anthropic_api_key": "sk-ant-sam"}},
        headers=sam.headers,
    )
    mine = client.get("/settings/", headers=alex.headers).json()["data"]
    assert mine["anthropic_api_key"] == "sk-ant-alex"


# ── Signing up ───────────────────────────────────────────────────────────────


def test_server_code_starts_a_household_and_household_code_joins_one(
    client, db, alex, monkeypatch
):
    monkeypatch.setenv("REGISTRATION_INVITE_CODE", "server-code")
    assert _signup(client, "a@example.com", "server-code").status_code == 201
    assert _signup(client, "b@example.com", _invite(client, alex)).status_code == 201
    a = db.query(User).filter(User.email == "a@example.com").one()
    b = db.query(User).filter(User.email == "b@example.com").one()
    assert (a.household_role, a.household_id != alex.household_id) == ("owner", True)
    assert (b.household_role, b.household_id) == ("member", alex.household_id)


def test_code_can_be_typed_sloppily(client, db, alex):
    code = _invite(client, alex)
    assert re.fullmatch(r"[A-Z2-9]{5}-[A-Z2-9]{5}", code)
    typed = f"  {code.lower().replace('-', ' ')} "
    assert _signup(client, "b@example.com", typed).status_code == 201
    assert len(alex.household.members) == 2


@pytest.mark.parametrize("server_code", [None, "server-code"])
def test_wrong_code_is_refused_rather_than_ignored(client, monkeypatch, server_code):
    if server_code:
        monkeypatch.setenv("REGISTRATION_INVITE_CODE", server_code)
    for code in ("ABCDE-FGHJK", "é", "-"):
        assert _signup(client, "x@example.com", code).status_code == 403


def test_expired_and_cancelled_codes_stop_working(client, db, alex):
    expired = create_invite(db, alex.household_id)
    expired.expires_at = datetime.utcnow() - timedelta(minutes=1)
    db.commit()
    assert _signup(client, "x@example.com", expired.code).status_code == 403
    code = _invite(client, alex)
    listed = client.get("/household", headers=alex.headers).json()["invites"]
    assert [i["code"] for i in listed] == [code]  # not the expired one
    client.delete(f"/household/invites/{listed[0]['id']}", headers=alex.headers)
    assert _signup(client, "x@example.com", code).status_code == 403


def test_closed_registration_also_closes_household_codes(client, alex, monkeypatch):
    code = _invite(client, alex)
    monkeypatch.setenv("ALLOW_REGISTRATION", "false")
    assert _signup(client, "x@example.com", code).status_code == 403


# ── Managing a household ─────────────────────────────────────────────────────


def test_only_the_owner_manages_and_sees_codes(client, alex, sam):
    _invite(client, alex)
    seen = client.get("/household", headers=sam.headers).json()
    assert (seen["is_owner"], seen["invites"]) == (False, [])
    assert [(m["name"], m["is_owner"], m["is_you"]) for m in seen["members"]] == [
        ("Alex", True, False),
        ("Sam", False, True),
    ]
    h = sam.headers
    assert client.post("/household/invites", headers=h).status_code == 403
    assert client.delete("/household/invites/1", headers=h).status_code == 403
    assert client.patch("/household", json={"name": "X"}, headers=h).status_code == 403
    assert client.delete(f"/household/members/{alex.id}", headers=h).status_code == 403


def test_owners_cannot_reach_into_other_households(client, alex, stranger):
    _invite(client, alex)
    h = stranger.headers
    assert client.delete("/household/invites/1", headers=h).status_code == 404
    assert client.delete(f"/household/members/{alex.id}", headers=h).status_code == 404


def test_joining_brings_your_plants_and_removes_the_empty_household(
    client, db, alex, stranger, add_plant
):
    add_plant(alex, "Monstera")
    add_plant(stranger, "Cactus")
    r = client.post(
        "/household/join",
        json={"code": _invite(client, alex)},
        headers=stranger.headers,
    )
    assert r.status_code == 200
    assert _names(client, alex) == _names(client, stranger) == ["Monstera", "Cactus"]
    assert db.query(Household).count() == 1
    assert r.json()["is_owner"] is False


def test_joining_needs_you_to_leave_a_shared_household_first(
    client, alex, sam, stranger
):
    code = {"code": _invite(client, stranger)}
    r = client.post("/household/join", json=code, headers=sam.headers)
    assert r.status_code == 409
    own = {"code": _invite(client, alex)}
    r = client.post("/household/join", json=own, headers=sam.headers)
    assert r.status_code == 400


def test_leaving_keeps_the_plants_in_the_household(client, alex, sam, add_plant):
    add_plant(sam, "Fern")
    r = client.post("/household/leave", headers=sam.headers)
    assert r.json()["is_owner"] is True
    assert _names(client, sam) == []
    assert _names(client, alex) == ["Fern"]
    assert client.post("/household/leave", headers=alex.headers).status_code == 400


def test_someone_takes_over_when_the_owner_leaves(client, alex, sam):
    client.post("/household/leave", headers=alex.headers)
    assert client.get("/household", headers=sam.headers).json()["is_owner"] is True


def test_a_removed_member_loses_access_at_once(client, alex, sam, add_plant):
    base = add_plant(alex)["base"]
    r = client.delete(f"/household/members/{sam.id}", headers=alex.headers)
    assert [m["name"] for m in r.json()["members"]] == ["Alex"]
    assert client.get(base, headers=sam.headers).status_code == 404
    r = client.delete(f"/household/members/{alex.id}", headers=alex.headers)
    assert r.status_code == 400


def test_demo_accounts_cannot_share(client, db, alex, monkeypatch):
    monkeypatch.setenv("KIOSK_MODE", "true")
    token = client.post("/auth/demo").json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    assert len(client.get("/plants/", headers=h).json()) == 3
    assert client.post("/household/invites", headers=h).status_code == 403
    code = {"code": _invite(client, alex)}
    assert client.post("/household/join", json=code, headers=h).status_code == 403


def test_demo_cleanup_leaves_no_empty_households(client, db, alex, monkeypatch):
    import asyncio

    monkeypatch.setenv("KIOSK_MODE", "true")
    client.post("/auth/demo")
    demo = db.query(User).filter(User.is_demo).one()
    demo.demo_expires_at = datetime.utcnow() - timedelta(hours=1)
    db.commit()
    household_id = alex.household_id
    monkeypatch.setattr(main, "SessionLocal", lambda: db)
    asyncio.run(main.cleanup_demo_users())
    assert [h.id for h in db.query(Household)] == [household_id]
    assert db.query(Plant).count() == 0


# ── Upgrading ────────────────────────────────────────────────────────────────


def test_upgrade_gives_everyone_their_own_plants_and_nobody_elses(
    tmp_path, monkeypatch
):
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    from core.database import Base

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    old = [
        "CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR NOT NULL,"
        " hashed_password VARCHAR NOT NULL, name VARCHAR NOT NULL, created_at DATETIME,"
        " is_demo BOOLEAN NOT NULL DEFAULT 0, demo_expires_at DATETIME,"
        " token_version INTEGER NOT NULL DEFAULT 0)",
        "CREATE TABLE plants (id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL,"
        " name VARCHAR NOT NULL, species VARCHAR, photo_url VARCHAR, location VARCHAR,"
        " notes TEXT, acquired_on DATETIME, created_at DATETIME)",
        "INSERT INTO users (id, email, hashed_password, name)"
        " VALUES (1, 'a@x.nl', 'x', 'Ann'), (2, 'b@x.nl', 'x', 'Bob')",
        "INSERT INTO plants (id, owner_id, name)"
        " VALUES (1, 1, 'Aloe'), (2, 2, 'Basil'), (3, 1, 'Agave')",
    ]
    with engine.begin() as conn:
        for stmt in old:
            conn.execute(text(stmt))
    Session = sessionmaker(bind=engine)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main, "SessionLocal", Session)
    for _ in range(2):  # the second start must change nothing
        Base.metadata.create_all(engine)
        main._run_migrations()
        main._assign_households()
        with Session() as db:
            assert {
                h.name: sorted(p.name for p in h.plants) for h in db.query(Household)
            } == {"Ann's household": ["Agave", "Aloe"], "Bob's household": ["Basil"]}
            assert {u.household_role for u in db.query(User)} == {"owner"}
    engine.dispose()


# ── Reminders ────────────────────────────────────────────────────────────────


def test_everyone_in_the_household_is_reminded(
    db, alex, sam, stranger, add_plant, monkeypatch
):
    import asyncio

    add_plant(alex)
    for user in (alex, sam, stranger):
        db.add(
            PushSubscription(user_id=user.id, endpoint=user.name, p256dh="p", auth="a")
        )
    db.commit()
    everyone = {user.id: user.name for user in (alex, sam, stranger)}
    sent = []
    monkeypatch.setattr(
        "routes.notifications.send_push",
        lambda sub, title, body: sent.append((everyone[sub.user_id], body)),
    )
    monkeypatch.setattr(main, "SessionLocal", lambda: db)

    class EightOClock(datetime):
        @classmethod
        def utcnow(cls):
            return datetime.now().replace(hour=8, minute=0)

    with monkeypatch.context() as m:
        m.setattr("datetime.datetime", EightOClock)  # main imports it when it runs
        asyncio.run(main.send_due_notifications())
    assert sorted(sent) == [
        ("Alex", "water your Monstera"),
        ("Sam", "water your Monstera"),
    ]
