from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.database import get_db
from core.households import create_invite, find_invite
from core.security import get_current_user
from models.household import Household, HouseholdInvite
from models.user import User
from models.watering import TaskReminder

router = APIRouter(prefix="/household", tags=["household"])


class MemberOut(BaseModel):
    id: int
    name: str
    is_owner: bool
    is_you: bool


class InviteOut(BaseModel):
    id: int
    code: str
    expires_at: datetime

    class Config:
        from_attributes = True


class HouseholdOut(BaseModel):
    id: int
    name: str
    is_owner: bool
    members: list[MemberOut]
    invites: list[InviteOut]  # only filled in for the owner


class HouseholdUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class JoinRequest(BaseModel):
    code: str


def _is_owner(user: User) -> bool:
    return user.household_role == "owner"


def _require_owner(current_user: User = Depends(get_current_user)) -> User:
    if current_user.is_demo:
        raise HTTPException(403, "Demo accounts cannot share a household.")
    if not _is_owner(current_user):
        raise HTTPException(403, "Only the household's owner can do that.")
    return current_user


def _describe(db: Session, user: User) -> HouseholdOut:
    household = user.household
    invites = (
        db.query(HouseholdInvite)
        .filter(
            HouseholdInvite.household_id == household.id,
            HouseholdInvite.expires_at > datetime.utcnow(),
        )
        .order_by(HouseholdInvite.id)
        .all()
        if _is_owner(user)
        else []
    )
    return HouseholdOut(
        id=household.id,
        name=household.name,
        is_owner=_is_owner(user),
        members=[
            MemberOut(
                id=m.id, name=m.name, is_owner=_is_owner(m), is_you=m.id == user.id
            )
            for m in household.members
        ],
        invites=invites,
    )


def _move_out(db: Session, user: User) -> None:
    """Put a user in a new household of their own. The plants stay behind."""
    old, was_owner = user.household, _is_owner(user)
    user.household = Household(name=f"{user.name}'s household")
    user.household_role = "owner"
    if was_owner:
        heir = min((m for m in old.members if m is not user), key=lambda m: m.id)
        heir.household_role = "owner"
    db.query(TaskReminder).filter(TaskReminder.user_id == user.id).delete()
    db.commit()


@router.get("", response_model=HouseholdOut)
def get_household(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return _describe(db, current_user)


@router.patch("", response_model=HouseholdOut)
def rename_household(
    data: HouseholdUpdate,
    db: Session = Depends(get_db),
    owner: User = Depends(_require_owner),
):
    owner.household.name = data.name.strip() or owner.household.name
    db.commit()
    return _describe(db, owner)


@router.post("/invites", response_model=InviteOut, status_code=201)
def add_invite(db: Session = Depends(get_db), owner: User = Depends(_require_owner)):
    """Create a code that lets people into this household for a week."""
    invite = create_invite(db, owner.household_id)
    db.commit()
    db.refresh(invite)
    return invite


@router.delete("/invites/{invite_id}", status_code=204)
def cancel_invite(
    invite_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(_require_owner),
):
    invite = (
        db.query(HouseholdInvite)
        .filter(
            HouseholdInvite.id == invite_id,
            HouseholdInvite.household_id == owner.household_id,
        )
        .first()
    )
    if not invite:
        raise HTTPException(404, "Invite not found")
    db.delete(invite)
    db.commit()


@router.post("/join", response_model=HouseholdOut)
def join_household(
    data: JoinRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Move an existing account into another household, plants included."""
    if current_user.is_demo:
        raise HTTPException(403, "Demo accounts cannot share a household.")
    invite = find_invite(db, data.code)
    if not invite:
        raise HTTPException(403, "Invalid invite code.")
    old, new = current_user.household, invite.household
    if old.id == new.id:
        raise HTTPException(400, "You're already in this household.")
    if len(old.members) > 1:
        # Which plants would come along is not obvious, so make it two steps.
        raise HTTPException(409, "Leave your current household first.")
    for plant in list(old.plants):
        plant.household = new
    current_user.household = new
    current_user.household_role = "member"
    db.flush()
    db.delete(old)
    db.commit()
    return _describe(db, current_user)


@router.post("/leave", response_model=HouseholdOut)
def leave_household(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    if len(current_user.household.members) == 1:
        raise HTTPException(400, "You're the only one in this household.")
    _move_out(db, current_user)
    return _describe(db, current_user)


@router.delete("/members/{user_id}", response_model=HouseholdOut)
def remove_member(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(_require_owner),
):
    member = next((m for m in owner.household.members if m.id == user_id), None)
    if not member:
        raise HTTPException(404, "Member not found")
    if member.id == owner.id:
        raise HTTPException(400, "To go yourself, leave the household instead.")
    _move_out(db, member)
    return _describe(db, owner)
