from datetime import date, datetime, timedelta
from math import ceil

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from core import seasons
from core.database import Base
from core.weather import drying, local, next_due, soaking


class CareSchedule(Base):
    __tablename__ = "care_schedules"

    id = Column(Integer, primary_key=True, index=True)
    plant_id = Column(Integer, ForeignKey("plants.id"), nullable=False)
    task_type = Column(String, default="water")  # "water", "fertilize", "mist", "repot"
    frequency_days = Column(Integer, nullable=False)  # repeat every N days
    # The same in winter, 0 to pause it. Empty: whatever suits the plant.
    winter_days = Column(Integer, nullable=True)
    last_done_at = Column(DateTime, nullable=True)
    next_due_at = Column(DateTime, nullable=True)
    notify_days_before = Column(
        Integer, default=0, nullable=False
    )  # notify N days before due
    # How to do it, e.g. "water when the top 3 cm is dry"
    notes = Column(Text, nullable=True)
    # Set while a task is postponed ("soil still wet"); cleared once it is done.
    snoozed_until = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    plant = relationship("Plant", back_populates="care_schedules")

    # ── Winter mode ──────────────────────────────────────────────────────────

    @property
    def _winter(self) -> str | None:
        return self.plant.owner.winter

    @property
    def auto_winter_days(self) -> int | None:
        """What it is in winter if nobody picks something. None if winter mode is off."""
        if self._winter not in seasons.WINTERS:
            return None
        return seasons.usual_winter_days(
            self.task_type, self.frequency_days, self.plant.species
        )

    def _days_in_winter(self) -> int:
        automatic = self.auto_winter_days
        if automatic is None:
            return self.frequency_days
        return automatic if self.winter_days is None else self.winter_days

    def is_winter(self, now: datetime) -> bool:
        """Whether the interval for winter applies. The weather, if we know it,
        is better than a guess for the season, but not than somebody's choice."""
        if self._weather and self.winter_days is None:
            return False
        return seasons.is_winter(self._winter, now)

    def is_paused(self, now: datetime) -> bool:
        return self.is_winter(now) and self._days_in_winter() == seasons.PAUSED

    @property
    def paused_until(self) -> date | None:
        now = datetime.utcnow()
        return seasons.winter_end(self._winter, now) if self.is_paused(now) else None

    def days_at(self, now: datetime) -> int:
        """The interval that applies now, 0 if it is paused."""
        return self._days_in_winter() if self.is_winter(now) else self.frequency_days

    def due_after(self, done_at: datetime) -> datetime:
        if self._weather:
            return self._dry_after(done_at)[0]
        return seasons.due_at(
            done_at, self.frequency_days, self._days_in_winter(), self._winter
        )

    def reschedule(self) -> None:
        """Work out the due date again, after something it depends on changed."""
        if self.next_due_at and not self.snoozed_until:
            self.next_due_at = self.due_after(self.last_done_at or self.created_at)

    # ── Weather ──────────────────────────────────────────────────────────────

    @property
    def follows_weather(self) -> bool:
        return bool(
            self.task_type == "water" and self.plant.outdoors and self.plant.owner.place
        )

    @property
    def _weather(self) -> list:
        return self.plant.owner.weather if self.follows_weather else []

    def _share(self, weather, day: date) -> float:
        """Which part of the interval a day outside uses up."""
        winter = seasons.is_winter(self._winter, day)
        if not (winter and self.winter_days is not None):
            known = drying(weather)
            if known is not None:
                return known / self.frequency_days
        days = self._days_in_winter() if winter else self.frequency_days
        return 1 / days if days else 0.0

    def _dry_after(self, done_at: datetime) -> tuple[datetime, date | None]:
        rain = self.plant.outdoors == "open"
        return next_due(self.plant.owner, done_at, self._share, rain, datetime.utcnow())

    @property
    def rained_on(self) -> date | None:
        """The last day since it was watered that rain did the job."""
        if not self._weather:
            return None
        return self._dry_after(self.last_done_at or self.created_at)[1]

    def days_to_dry(self, until: datetime) -> float | None:
        """What the time since the last watering comes to on the scale of the
        interval: two hot days can count for three. None if rain got in between."""
        passed = (until - self.last_done_at) / timedelta(days=1)
        if not self._weather:
            return passed
        owner = self.plant.owner
        weather = {day.day: day for day in owner.weather}
        total = 0.0
        for count in range(ceil(passed)):
            day = local(owner, self.last_done_at + timedelta(days=count)).date()
            if self.plant.outdoors == "open" and soaking(weather.get(day)):
                return None
            total += self._share(weather.get(day), day) * min(1, passed - count)
        return total * self.days_at(until)
