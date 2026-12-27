from sqlalchemy import Column, Date, Float, ForeignKey, Integer

from core.database import Base


class WeatherDay(Base):
    """One day of weather where somebody lives, past or forecast."""

    __tablename__ = "weather_days"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    day = Column(Date, nullable=False)  # on the calendar of that place
    high = Column(Float, nullable=True)  # °C
    low = Column(Float, nullable=True)  # °C, mostly reached just before sunrise
    rain = Column(Float, nullable=True)  # mm
    # What a lawn would lose that day (reference evapotranspiration, mm). Sun,
    # heat, wind and dry air are all in it.
    evaporation = Column(Float, nullable=True)
