"""Who may see which plants, and the codes that let people into a household."""

import re
import secrets
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Query, Session

from models.household import HouseholdInvite
from models.plant import Plant
from models.user import User

INVITE_DAYS = 7
# No I, L, O, 0 or 1, so a code survives being read out loud.
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def household_plants(db: Session, user: User) -> Query:
    """Every plant the user may see. All plant access goes through here."""
    return db.query(Plant).filter(Plant.household_id == user.household_id)


def get_household_plant(plant_id: int, db: Session, user: User) -> Plant:
    plant = household_plants(db, user).filter(Plant.id == plant_id).first()
    if not plant:
        raise HTTPException(status_code=404, detail="Plant not found")
    return plant


def create_invite(db: Session, household_id: int) -> HouseholdInvite:
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(10))
    invite = HouseholdInvite(
        household_id=household_id,
        code=f"{raw[:5]}-{raw[5:]}",
        expires_at=datetime.utcnow() + timedelta(days=INVITE_DAYS),
    )
    db.add(invite)
    return invite


def find_invite(db: Session, code: str) -> HouseholdInvite | None:
    """The live invite for a code, however it was typed (case, spaces, dash)."""
    raw = re.sub(r"[^A-Z0-9]", "", code.upper())
    return (
        db.query(HouseholdInvite)
        .filter(
            HouseholdInvite.code == f"{raw[:5]}-{raw[5:]}",
            HouseholdInvite.expires_at > datetime.utcnow(),
        )
        .first()
    )
