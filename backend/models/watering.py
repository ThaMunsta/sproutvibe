from datetime import date, datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from core import seasons
from core.database import Base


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
        return seasons.due_at(
            done_at, self.frequency_days, self._days_in_winter(), self._winter
        )

    def reschedule(self) -> None:
        """Work out the due date again, after something it depends on changed."""
        if self.next_due_at and not self.snoozed_until:
            self.next_due_at = self.due_after(self.last_done_at or self.created_at)
