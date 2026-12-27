from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String
from sqlalchemy.orm import relationship

from core.database import Base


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

    # When it is winter there: a key of core.seasons.WINTERS, or "off"
    winter = Column(String, nullable=False, default="off", server_default="off")
    # Where they live, for the weather (see core/weather.py). Empty until they say so.
    place = Column(String, nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    timezone = Column(String, nullable=True)
    weather_at = Column(DateTime, nullable=True)  # when we last got it

    plants = relationship("Plant", back_populates="owner", cascade="all, delete-orphan")
    weather = relationship(
        "WeatherDay", cascade="all, delete-orphan", order_by="WeatherDay.day"
    )
