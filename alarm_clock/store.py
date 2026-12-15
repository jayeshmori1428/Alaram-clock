"""Persist alarms in a small JSON file (configuration, not a database)."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import date, time
from pathlib import Path
from typing import List, Optional

from .models import Alarm, Repeat

ENV_VAR = "ALARM_CLOCK_FILE"
FORMAT_VERSION = 1


def default_path() -> Path:
    override = os.environ.get(ENV_VAR)
    return Path(override) if override else Path.home() / ".alarm_clock.json"


class StoreError(Exception):
    """The alarm file exists but cannot be used. We never overwrite it silently."""


class AlarmStore:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else default_path()

    def load(self) -> List[Alarm]:
        if not self.path.exists():
            return []
        try:
            with self.path.open(encoding="utf-8") as fh:
                data = json.load(fh)
            return [Alarm.from_dict(item) for item in data["alarms"]]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise StoreError(
                f"{self.path} is not a valid alarm file ({exc}). Fix or delete it."
            ) from exc

    def save(self, alarms: List[Alarm]) -> None:
        """Write via a temp file + os.replace so a crash can't leave a half-written file."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": FORMAT_VERSION, "alarms": [a.to_dict() for a in alarms]}
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".alarms-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def add(self, at: time, repeat: Repeat, label: str = "", on_date: Optional[date] = None) -> Alarm:
        alarms = self.load()
        alarm = Alarm(
            id=max((a.id for a in alarms), default=0) + 1,
            at=at,
            repeat=repeat,
            label=label,
            on_date=on_date,
        )
        alarms.append(alarm)
        self.save(alarms)
        return alarm

    def remove(self, alarm_id: int) -> bool:
        alarms = self.load()
        kept = [a for a in alarms if a.id != alarm_id]
        if len(kept) == len(alarms):
            return False
        self.save(kept)
        return True

    def update(self, alarm: Alarm) -> None:
        """Replace the stored alarm with the same id (no-op if it was removed meanwhile)."""
        alarms = self.load()
        changed = False
        for i, existing in enumerate(alarms):
            if existing.id == alarm.id:
                alarms[i] = alarm
                changed = True
        if changed:
            self.save(alarms)
