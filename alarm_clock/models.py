"""Domain model: an Alarm and the pure logic that decides when it next rings.

Nothing in this module reads the clock or touches I/O, so every rule here can be
tested with fixed datetimes.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, Dict, Optional


class Repeat(str, enum.Enum):
    ONCE = "once"
    DAILY = "daily"
    WEEKDAYS = "weekdays"
    WEEKENDS = "weekends"

    def allows(self, day: date) -> bool:
        """Whether an alarm with this repeat mode may ring on `day`."""
        if self is Repeat.WEEKDAYS:
            return day.weekday() < 5
        if self is Repeat.WEEKENDS:
            return day.weekday() >= 5
        return True


@dataclass
class Alarm:
    id: int
    at: time
    repeat: Repeat = Repeat.ONCE
    label: str = ""
    enabled: bool = True
    on_date: Optional[date] = None  # only set for one-off (ONCE) alarms

    def __post_init__(self) -> None:
        if self.repeat is Repeat.ONCE and self.on_date is None:
            raise ValueError("a one-off alarm needs a date")
        if self.repeat is not Repeat.ONCE and self.on_date is not None:
            raise ValueError("a repeating alarm must not have a date")

    def next_trigger(self, after: datetime) -> Optional[datetime]:
        """The first moment strictly after `after` at which this alarm rings.

        Returns None if the alarm is disabled or a one-off alarm is in the past.
        """
        if not self.enabled:
            return None
        if self.repeat is Repeat.ONCE:
            assert self.on_date is not None
            when = datetime.combine(self.on_date, self.at)
            return when if when > after else None
        # Any repeat mode has a matching day within the next 7 days.
        for offset in range(8):
            day = after.date() + timedelta(days=offset)
            if self.repeat.allows(day):
                when = datetime.combine(day, self.at)
                if when > after:
                    return when
        return None  # unreachable for valid repeat modes

    @property
    def time_text(self) -> str:
        return self.at.strftime("%H:%M:%S" if self.at.second else "%H:%M")

    @property
    def status(self) -> str:
        if self.enabled:
            return "on"
        return "done" if self.repeat is Repeat.ONCE else "off"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "at": self.at.isoformat(),
            "repeat": self.repeat.value,
            "label": self.label,
            "enabled": self.enabled,
            "on_date": self.on_date.isoformat() if self.on_date else None,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Alarm":
        on_date = data.get("on_date")
        return cls(
            id=int(data["id"]),
            at=time.fromisoformat(data["at"]),
            repeat=Repeat(data.get("repeat", "once")),
            label=str(data.get("label", "")),
            enabled=bool(data.get("enabled", True)),
            on_date=date.fromisoformat(on_date) if on_date else None,
        )


def next_date_for(at: time, now: datetime) -> date:
    """The date a one-off alarm at `at` should ring: today if still ahead, else tomorrow."""
    today = now.date()
    if datetime.combine(today, at) > now:
        return today
    return today + timedelta(days=1)
