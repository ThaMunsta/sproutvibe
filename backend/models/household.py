from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from core.database import Base


class Household(Base):
    """The people who share a set of plants. Every user is in exactly one."""

    __tablename__ = "households"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    members = relationship("User", back_populates="household", order_by="User.id")
    plants = relationship("Plant", back_populates="household")
    invites = relationship(
        "HouseholdInvite", back_populates="household", cascade="all, delete-orphan"
    )


class HouseholdInvite(Base):
    __tablename__ = "household_invites"

    id = Column(Integer, primary_key=True, index=True)
    household_id = Column(Integer, ForeignKey("households.id"), nullable=False)
    code = Column(String, unique=True, index=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)

    household = relationship("Household", back_populates="invites")
