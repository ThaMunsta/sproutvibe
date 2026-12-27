from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from core.database import Base
from models.household import Household


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    name = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_demo = Column(Boolean, default=False, nullable=False)
    demo_expires_at = Column(DateTime, nullable=True)  # NULL for real users
    # Bumped when the password changes, which invalidates tokens issued before
    # it. Tokens live a year, so without this a password change would revoke
    # nothing for anyone already holding one.
    token_version = Column(Integer, nullable=False, default=0, server_default="0")

    # NOT NULL on new databases. Upgraded ones get it as a nullable column that
    # main._assign_households fills in on startup.
    household_id = Column(Integer, ForeignKey("households.id"), nullable=False)
    household_role = Column(  # "owner" (manages people and invites) | "member"
        String, nullable=False, default="owner", server_default="owner"
    )

    household = relationship("Household", back_populates="members")
    plants = relationship("Plant", back_populates="owner", cascade="all, delete-orphan")

    def __init__(self, **kwargs):
        # Every new user starts out owning a household of their own unless they
        # are created into one, so no code path can leave somebody without.
        if "household" not in kwargs and "household_id" not in kwargs:
            kwargs["household"] = Household(name=f"{kwargs.get('name')}'s household")
        super().__init__(**kwargs)
