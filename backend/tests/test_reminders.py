"""Reminders in a household: who gets them, their buttons, and the follow-ups."""

import asyncio
from datetime import datetime, timedelta

import pytest

import main
from core.reminders import MAX_SEPARATE, SUMMARY_TAG
from models.watering import CareSchedule


@pytest.fixture()
def sent(monkeypatch):
    """Every push as (first name of the recipient, message)."""
    log = []
    monkeypatch.setattr(
        "routes.notifications.send_push",
        lambda sub, **message: log.append((sub.endpoint.split("/")[-1], message)),
    )
    return log


@pytest.fixture()
def phone(client):
    def _phone(user, hour=None, **settings):
        """Turn on push the way the app does, reminder time included."""
        client.post(
            "/notifications/subscribe",
            json={
                "endpoint": f"https://push.test/{user.name}",
                "keys": {"p256dh": "k", "auth": "a"},
            },
            headers=user.headers,
        )
        hour = datetime.utcnow().hour if hour is None else hour
        data = {"notifications_hour": str(hour), **settings}
        r = client.put("/settings/", json={"data": data}, headers=user.headers)
        assert r.status_code == 200

    return _phone


@pytest.fixture()
def alex(person):
    return person("Alex")


@pytest.fixture()
def sam(person, alex):
    return person("Sam", household_of=alex)


@pytest.fixture()
def due(client):
    def _due(user, name="Monstera", **fields):
        plant = client.post("/plants/", json={"name": name}, headers=user.headers)
        base = f"/plants/{plant.json()['id']}"
        last = (datetime.utcnow() - timedelta(days=8)).isoformat()
        r = client.post(
            f"{base}/schedules/",
            json={"frequency_days": 7, "last_done_at": last, **fields},
            headers=user.headers,
        )
        return f"{base}/schedules/{r.json()['id']}"

    return _due


@pytest.fixture()
def run(client, db, sent, monkeypatch):
    class _KeepOpen:
        """The job closes its session, which the test still needs."""

        def __getattr__(self, name):
            return getattr(db, name)

        def close(self):
            pass

    def _run():
        with monkeypatch.context() as m:
            m.setattr(main, "SessionLocal", _KeepOpen)
            asyncio.run(main.send_due_notifications())
        out = list(sent)
        sent.clear()
        return out

    return _run


def _press(client, message, action="done"):
    return client.post(
        "/schedules/notification-action",
        json={"token": message["token"], "action": action},
    )


# ── Who is reminded ──────────────────────────────────────────────────────────


def test_saving_a_reminder_hour_does_not_break_reminders(client, alex, phone, due, run):
    # Settings are stored encrypted. The job used to read the hour raw, so one
    # saved hour crashed it for everybody on the server.
    phone(alex)
    due(alex)
    assert [who for who, _ in run()] == ["Alex"]


def test_each_member_is_reminded_at_their_own_hour(client, alex, sam, phone, due, run):
    due(alex)
    phone(alex)
    phone(sam, hour=(datetime.utcnow().hour + 5) % 24)
    assert [who for who, _ in run()] == ["Alex"]
    phone(sam)
    assert sorted(who for who, _ in run()) == ["Alex", "Sam"]


def test_turning_reminders_off_is_respected(client, alex, phone, due, run):
    due(alex)
    phone(alex, notifications_enabled="false")
    assert run() == []


def test_other_households_are_not_reminded(client, alex, person, phone, due, run):
    stranger = person("Stranger")
    due(alex)
    phone(alex)
    phone(stranger)
    assert [who for who, _ in run()] == ["Alex"]


# ── What it looks like ───────────────────────────────────────────────────────


def test_a_reminder_opens_its_plant_and_has_buttons(client, alex, phone, due, run):
    url = due(alex)
    due(alex, "Fern", task_type="mist")
    phone(alex)
    water, mist = (m for _, m in run())
    assert water["title"] == "🌱 Water your Monstera"
    assert water["body"] == "Overdue"
    assert water["url"] == url.split("/schedules")[0]
    assert [a["title"] for a in water["actions"]] == ["Done", "Still wet"]
    assert [a["title"] for a in mist["actions"]] == ["Done"]


def test_many_tasks_become_one_reminder(client, alex, phone, due, run):
    for i in range(MAX_SEPARATE + 3):
        due(alex, f"Plant{i}")
    phone(alex)
    [(_, message)] = run()
    assert message["title"] == "🌱 6 tasks overdue"
    assert message["body"].endswith("water your Plant4 and 1 more")
    assert message["tag"] == SUMMARY_TAG
    assert "token" not in message


# ── The buttons ──────────────────────────────────────────────────────────────


def test_done_button_marks_the_plant_without_a_login(client, db, alex, phone, due, run):
    due(alex)
    phone(alex)
    [(_, message)] = run()
    r = _press(client, message)
    assert (r.status_code, r.json()["status"]) == (200, "ok")
    task = db.query(CareSchedule).one()
    assert task.next_due_at > datetime.utcnow()
    assert task.last_done_by == "Alex"


def test_a_button_survives_a_new_interval(client, alex, phone, due, run):
    url = due(alex)
    phone(alex)
    [(_, message)] = run()
    client.patch(url, json={"frequency_days": 5}, headers=alex.headers)
    assert _press(client, message).json()["status"] == "ok"


def test_still_wet_button_postpones(client, db, alex, phone, due, run):
    due(alex)
    phone(alex)
    [(_, message)] = run()
    assert _press(client, message, "snooze").json()["status"] == "ok"
    task = db.query(CareSchedule).one()
    assert task.snoozed_until == task.next_due_at > datetime.utcnow()


def test_a_late_press_does_not_water_twice(client, db, alex, sam, phone, due, run):
    due(alex)
    phone(alex)
    phone(sam)
    reminders = dict(run())
    _press(client, reminders["Sam"])
    first = db.query(CareSchedule).one().last_done_at
    r = _press(client, reminders["Alex"]).json()
    assert r == {"status": "already", "message": "Sam already took care of Monstera."}
    assert db.query(CareSchedule).one().last_done_at == first


def test_button_token_is_not_a_login_and_a_login_is_not_a_button_token(
    client, alex, phone, due, run
):
    due(alex)
    phone(alex)
    [(_, message)] = run()
    h = {"Authorization": f"Bearer {message['token']}"}
    assert client.get("/auth/me", headers=h).status_code == 401
    login = alex.headers["Authorization"].split()[1]
    assert _press(client, {"token": login}).status_code == 401
    assert _press(client, {"token": "nonsense"}).status_code == 401


def test_button_dies_with_a_password_change_or_leaving(
    client, db, alex, sam, phone, due, run
):
    due(alex)
    phone(sam)
    [(_, message)] = run()
    client.post("/household/leave", headers=sam.headers)
    assert _press(client, message).status_code == 404
    sam.token_version = 1
    db.commit()
    assert _press(client, message).status_code == 401
    assert db.query(CareSchedule).one().last_done_by is None


# ── Follow-ups ───────────────────────────────────────────────────────────────


def test_others_who_were_reminded_hear_who_did_it(
    client, alex, sam, phone, due, run, sent
):
    url = due(alex)
    phone(alex)
    phone(sam)
    reminder = dict(run())["Alex"]
    client.post(f"{url}/done", headers=sam.headers)
    [(who, message)] = sent
    assert who == "Alex"  # not Sam, who did it
    assert message["title"] == "Sam took care of Monstera"
    assert message["tag"] == reminder["tag"]  # replaces the outdated reminder
    assert message["silent"] is True
    sent.clear()
    client.post(f"{url}/done", headers=sam.headers)
    assert sent == []  # only once


def test_no_follow_up_for_someone_who_was_never_reminded(
    client, alex, sam, phone, due, run, sent
):
    url = due(alex)
    phone(alex, hour=(datetime.utcnow().hour + 5) % 24)
    phone(sam)
    run()
    client.post(f"{url}/done", headers=sam.headers)
    assert sent == []


def test_others_hear_that_the_soil_was_still_wet(
    client, alex, sam, phone, due, run, sent
):
    due(alex)
    phone(alex)
    phone(sam)
    _press(client, dict(run())["Sam"], "snooze")
    [(who, message)] = sent
    assert (who, message["title"]) == ("Alex", "Sam checked Monstera")
    assert message["body"] == "The soil is still wet. Next check in 2 days."


def test_a_combined_reminder_counts_down(client, alex, sam, phone, due, run, sent):
    urls = [due(alex, f"Plant{i}") for i in range(MAX_SEPARATE + 1)]
    phone(alex)
    run()
    for url in urls:
        client.post(f"{url}/done", headers=sam.headers)
    messages = [m for _, m in sent]
    assert {m["tag"] for m in messages} == {SUMMARY_TAG}
    assert messages[0]["body"] == (
        "Still to do: water your Plant1, water your Plant2, water your Plant3"
    )
    assert messages[-1]["body"] == "That was the last one."


def test_dev_toolbar_can_send_a_reminder_with_buttons(client, alex, phone, due, sent):
    from routes.dev import router

    main.app.include_router(router)
    try:
        url = due(alex)
        phone(alex)
        task_id = url.split("/")[-1]
        r = client.post(f"/dev/notify-schedule/{task_id}", headers=alex.headers)
        assert r.json() == {"sent": 1}
        assert _press(client, sent[0][1]).json()["status"] == "ok"
    finally:
        del main.app.router.routes[-len(router.routes) :]
