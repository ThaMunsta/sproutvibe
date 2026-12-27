"""What reminders say, who gets a follow-up, and what their buttons may do."""

from datetime import datetime, timedelta

from jose import JWTError, jwt
from sqlalchemy.orm import Session

from core.config import settings
from core.crypto import decrypt_value
from models.push_subscription import PushSubscription
from models.setting import Setting
from models.user import User
from models.watering import CareSchedule, TaskReminder

# Up to this many tasks each get their own notification, with buttons. More
# than that would flood the phone, so they are combined into one.
MAX_SEPARATE = 3
SUMMARY_TAG = "due-summary"
DEFAULT_HOUR = 8
ACTION_TOKEN_DAYS = 7
DONE_WORDS = {
    "water": "Watered",
    "fertilize": "Fertilized",
    "mist": "Misted",
    "repot": "Repotted",
}

# (subscription, keyword arguments for send_push)
Push = tuple[PushSubscription, dict]


def first_name(user: User) -> str:
    return (user.name or "").split(" ")[0] or "Someone"


def task_label(schedule: CareSchedule) -> str:
    name = schedule.plant.name
    if schedule.snoozed_until and schedule.task_type == "water":
        return f"check if {name}'s soil is dry yet"
    return f"{schedule.task_type} your {name}"


# ── Preferences ──────────────────────────────────────────────────────────────


def _setting(db: Session, user_id: int, key: str) -> str | None:
    row = (
        db.query(Setting).filter(Setting.user_id == user_id, Setting.key == key).first()
    )
    # Every setting is stored encrypted, the reminder hour included.
    return decrypt_value(row.value) if row and row.value else None


def wants_reminder_at(db: Session, user_id: int, hour: int) -> bool:
    if _setting(db, user_id, "notifications_enabled") == "false":
        return False
    preferred = _setting(db, user_id, "notifications_hour") or ""
    return hour == (int(preferred) if preferred.isdigit() else DEFAULT_HOUR)


# ── Notification buttons ─────────────────────────────────────────────────────


def task_state(schedule: CareSchedule) -> str:
    """Changes when somebody does or postpones the task."""
    return f"{schedule.last_done_at}|{schedule.snoozed_until}"


def make_action_token(schedule: CareSchedule, user: User) -> str:
    """Lets a notification button act on one task, once, as one user.

    The service worker has no access to the login token. This one has no "sub"
    claim, so it is useless as a login, and it is tied to the state of the task,
    so it stops working as soon as anybody has dealt with it.
    """
    return jwt.encode(
        {
            "use": "task-action",
            "uid": user.id,
            "tv": user.token_version or 0,
            "sid": schedule.id,
            "state": task_state(schedule),
            "exp": datetime.utcnow() + timedelta(days=ACTION_TOKEN_DAYS),
        },
        settings.JWT_SECRET,
        algorithm="HS256",
    )


def read_action_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    except JWTError:
        return None
    return payload if payload.get("use") == "task-action" else None


# ── Messages ─────────────────────────────────────────────────────────────────


def task_message(schedule: CareSchedule, user: User, now: datetime) -> dict:
    label = task_label(schedule)
    actions = [{"action": "done", "title": "Done"}]
    if schedule.task_type == "water":
        actions.append({"action": "snooze", "title": "Still wet"})
    return {
        "title": f"🌱 {label[0].upper()}{label[1:]}",
        "body": "Overdue" if schedule.next_due_at < now else "Due today",
        "url": f"/plants/{schedule.plant_id}",
        "tag": f"task-{schedule.id}",
        "actions": actions,
        "token": make_action_token(schedule, user),
    }


def _join_labels(schedules: list[CareSchedule]) -> str:
    text = ", ".join(task_label(s) for s in schedules[:5])
    return f"{text} and {len(schedules) - 5} more" if len(schedules) > 5 else text


def summary_message(schedules: list[CareSchedule], now: datetime) -> dict:
    overdue = [s for s in schedules if s.next_due_at < now]
    if overdue:
        title = f"🌱 {len(overdue)} task{'s' if len(overdue) != 1 else ''} overdue"
    else:
        title = f"🌱 {len(schedules)} tasks due today"
    rest = [s for s in schedules if s not in overdue]
    return {"title": title, "body": _join_labels(overdue + rest), "tag": SUMMARY_TAG}


def remind(
    db: Session, user: User, schedules: list[CareSchedule], now: datetime
) -> list[Push]:
    """Build a user's reminders and note what they were told about."""
    subs = db.query(PushSubscription).filter(PushSubscription.user_id == user.id).all()
    if not subs or not schedules:
        return []
    combined = len(schedules) > MAX_SEPARATE
    messages = (
        [summary_message(schedules, now)]
        if combined
        else [task_message(s, user, now) for s in schedules]
    )
    db.query(TaskReminder).filter(TaskReminder.user_id == user.id).delete()
    db.add_all(
        TaskReminder(schedule_id=s.id, user_id=user.id, in_summary=combined)
        for s in schedules
    )
    db.commit()
    return [(sub, m) for sub in subs for m in messages]


def follow_up(
    db: Session, schedule: CareSchedule, actor: User, title: str, body: str
) -> list[Push]:
    """Tell the others who were reminded of this task that `actor` handled it.

    It reuses the reminder's tag, so it replaces the outdated reminder instead
    of adding another notification, and it makes no sound.
    """
    told = db.query(TaskReminder).filter(TaskReminder.schedule_id == schedule.id).all()
    recipients = [(r.user_id, r.in_summary) for r in told if r.user_id != actor.id]
    for reminder in told:
        db.delete(reminder)
    db.commit()

    pushes: list[Push] = []
    for user_id, in_summary in recipients:
        message = {
            "title": title,
            "body": body,
            "url": f"/plants/{schedule.plant_id}",
            "tag": f"task-{schedule.id}",
            "silent": True,
        }
        if in_summary:
            left = (
                db.query(CareSchedule)
                .join(TaskReminder, TaskReminder.schedule_id == CareSchedule.id)
                .filter(TaskReminder.user_id == user_id, TaskReminder.in_summary)
                .order_by(CareSchedule.next_due_at)
                .all()
            )
            message |= {
                "body": f"Still to do: {_join_labels(left)}"
                if left
                else "That was the last one.",
                "url": "/",
                "tag": SUMMARY_TAG,
            }
        subs = db.query(PushSubscription).filter(PushSubscription.user_id == user_id)
        pushes += [(sub, message) for sub in subs]
    return pushes


def deliver(pushes: list[Push]) -> None:
    from routes.notifications import send_push

    for sub, message in pushes:
        send_push(sub, **message)
