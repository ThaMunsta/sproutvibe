from datetime import datetime, timedelta

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from core.database import Base


class CareSchedule(Base):
    __tablename__ = "care_schedules"

    id = Column(Integer, primary_key=True, index=True)
    plant_id = Column(Integer, ForeignKey("plants.id"), nullable=False)
    task_type = Column(String, default="water")  # "water", "fertilize", "mist", "repot"
    frequency_days = Column(Integer, nullable=False)  # repeat every N days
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

    def due_after(self, done_at: datetime) -> datetime:
        return done_at + timedelta(days=self.frequency_days)
