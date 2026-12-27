"""The hourly job that sends reminders."""

import asyncio
from datetime import datetime, timedelta

import pytest

import main
from models.push_subscription import PushSubscription


@pytest.fixture()
def run(client, db, monkeypatch):
    """Run the hourly job, and return who got a push."""

    class _KeepOpen:
        """The job closes its session, which the test still needs."""

        def __getattr__(self, name):
            return getattr(db, name)

        def close(self):
            pass

    def _run():
        told = []
        with monkeypatch.context() as m:
            m.setattr(main, "SessionLocal", _KeepOpen)
            m.setattr(
                "routes.notifications.send_push",
                lambda sub, title, body: told.append(sub.endpoint),
            )
            asyncio.run(main.send_due_notifications())
        return told

    return _run


@pytest.fixture()
def due(client, db, test_user, auth_headers):
    """A plant that needs water, and a phone to say so on."""
    plant = client.post("/plants/", json={"name": "Monstera"}, headers=auth_headers)
    last = (datetime.utcnow() - timedelta(days=8)).isoformat()
    client.post(
        f"/plants/{plant.json()['id']}/schedules/",
        json={"frequency_days": 7, "last_done_at": last},
        headers=auth_headers,
    )
    db.add(
        PushSubscription(user_id=test_user.id, endpoint="phone", p256dh="k", auth="a")
    )
    db.commit()


def _save(client, headers, **data):
    r = client.put("/settings/", json={"data": data}, headers=headers)
    assert r.status_code == 200


def test_a_saved_hour_is_used(client, auth_headers, due, run):
    # Settings are stored encrypted. The job read the hour raw, so one saved
    # hour crashed it for everybody on the server.
    hour = datetime.utcnow().hour
    _save(client, auth_headers, notifications_hour=str(hour))
    assert run() == ["phone"]
    _save(client, auth_headers, notifications_hour=str((hour + 5) % 24))
    assert run() == []


def test_reminders_can_be_turned_off(client, auth_headers, due, run):
    # For the same reason this had no effect.
    hour = str(datetime.utcnow().hour)
    _save(client, auth_headers, notifications_hour=hour, notifications_enabled="false")
    assert run() == []
