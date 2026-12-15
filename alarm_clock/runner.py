"""The foreground loop that makes alarms ring.

Core idea: each tick asks "did any alarm have an occurrence in (last_check, now]?".
Checking an interval rather than "is it exactly 07:00 now?" means a late tick
(slow terminal, laptop sleep, a prompt waiting for input) can never skip an alarm,
and the same occurrence can never ring twice.
"""
from __future__ import annotations

import sys
import time as _time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable, List, Optional, TextIO, Tuple

from .models import Alarm, Repeat
from .parsing import humanize
from .store import AlarmStore

RANG, MISSED, SNOOZE = "rang", "missed", "snooze"
BIG_CLOCK_JUMP = timedelta(hours=1)


@dataclass
class Event:
    kind: str
    alarm: Alarm
    due: datetime


class Ringer:
    """Shows the alarm. Kept separate so tests (or a future sound backend) can replace it."""

    def __init__(self, out: TextIO = sys.stdout, sound: bool = True) -> None:
        self.out = out
        self.sound = sound

    def ring(self, alarm: Alarm, due: datetime) -> None:
        bar = "*" * 44
        label = f"  {alarm.label}" if alarm.label else ""
        self.out.write(f"\n{bar}\n  ALARM #{alarm.id}  {due:%H:%M:%S}{label}\n{bar}\n")
        if self.sound:
            self.out.write("\a\a\a")
        self.out.flush()


class Runner:
    def __init__(
        self,
        store: AlarmStore,
        *,
        clock: Callable[[], datetime] = datetime.now,
        ringer: Optional[Ringer] = None,
        ask: Callable[[str], str] = input,
        say: Callable[[str], None] = print,
        grace: timedelta = timedelta(minutes=5),
        snooze: timedelta = timedelta(minutes=5),
    ) -> None:
        self.store = store
        self.clock = clock
        self.ringer = ringer or Ringer()
        self.ask = ask
        self.say = say
        self.grace = grace
        self.snooze = snooze
        self._last_check: Optional[datetime] = None
        self._snoozes: List[Tuple[datetime, Alarm]] = []

    def tick(self, now: datetime) -> List[Event]:
        """Process everything due in (last_check, now]. Returns what happened."""
        if self._last_check is None:
            # First tick: start the window now rather than ringing a backlog.
            self._last_check = now
            return []
        if now < self._last_check:
            if self._last_check - now > BIG_CLOCK_JUMP:
                # The user deliberately changed the clock: follow it.
                self._last_check = now
            # Small step back (e.g. NTP correction): keep the high-water mark,
            # so an alarm that already rang can't ring a second time.
            return []

        window_start, self._last_check = self._last_check, now
        events: List[Event] = []

        for alarm in self.store.load():  # reload each tick so `alarm add` in another terminal is picked up
            due = alarm.next_trigger(window_start)
            if due is None or due > now:
                continue
            if now - due > self.grace:
                events.append(Event(MISSED, alarm, due))
                self.say(f"Missed alarm #{alarm.id} ({alarm.time_text}) - it was due {humanize(now - due)} ago.")
            else:
                events.append(Event(RANG, alarm, due))
                self._ring(alarm, due)
            if alarm.repeat is Repeat.ONCE:
                alarm.enabled = False
                self.store.update(alarm)

        # Split off due snoozes first: ringing one may add a new snooze to the list.
        due_snoozes = [s for s in self._snoozes if s[0] <= now]
        self._snoozes = [s for s in self._snoozes if s[0] > now]
        for when, alarm in due_snoozes:
            events.append(Event(SNOOZE, alarm, when))
            self._ring(alarm, when)
        return events

    def _ring(self, alarm: Alarm, due: datetime) -> None:
        self.ringer.ring(alarm, due)
        try:
            answer = self.ask(f"[Enter] dismiss   [s] snooze {humanize(self.snooze)}: ")
        except EOFError:  # no interactive stdin: treat as dismissed
            answer = ""
        if answer.strip().lower().startswith("s"):
            until = self.clock() + self.snooze
            self._snoozes.append((until, alarm))
            self.say(f"Snoozed until {until:%H:%M:%S}.")
        else:
            self.say("Dismissed.")

    def run_forever(self, tick_seconds: float = 1.0, sleep: Callable[[float], None] = _time.sleep) -> None:
        now = self.clock()
        upcoming = self._upcoming(now)
        self.say(f"Alarm clock running ({len(upcoming)} active). Press Ctrl+C to quit.")
        if upcoming:
            when, alarm = upcoming[0]
            self.say(f"Next: #{alarm.id} at {when:%a %H:%M:%S} (in {humanize(when - now)}).")
        while True:
            self.tick(self.clock())
            sleep(tick_seconds)

    def _upcoming(self, now: datetime) -> List[Tuple[datetime, Alarm]]:
        pairs = []
        for alarm in self.store.load():
            when = alarm.next_trigger(now)
            if when is not None:
                pairs.append((when, alarm))
        pairs.sort(key=lambda p: p[0])
        return pairs
