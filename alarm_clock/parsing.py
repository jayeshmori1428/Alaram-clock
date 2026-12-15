"""Parse the time formats people actually type."""
from __future__ import annotations

import re
from datetime import time, timedelta

_CLOCK = re.compile(
    r"^(?P<h>\d{1,2})(?::(?P<m>\d{2}))?(?::(?P<s>\d{2}))?\s*(?P<ampm>[ap]\.?m\.?)?$",
    re.IGNORECASE,
)
_DURATION = re.compile(r"^(?:(?P<h>\d+)h)?(?:(?P<m>\d+)m)?(?:(?P<s>\d+)s)?$", re.IGNORECASE)


class ParseError(ValueError):
    """Raised for input the user should fix; the message is shown as-is."""


def parse_clock(text: str) -> time:
    """Parse '07:30', '7:30pm', '6am', '23:05:10' into a time of day."""
    raw = text.strip()
    match = _CLOCK.match(raw)
    if not match:
        raise ParseError(f"can't read time {text!r}; try 07:30, 7:30pm or +10m")
    hour = int(match["h"])
    minute = int(match["m"] or 0)
    second = int(match["s"] or 0)
    ampm = match["ampm"]
    if ampm:
        if not 1 <= hour <= 12:
            raise ParseError(f"hour must be 1-12 with am/pm, got {hour}")
        hour = hour % 12 + (12 if ampm.lower().startswith("p") else 0)
    elif match["m"] is None:
        raise ParseError(f"{text!r} is ambiguous; use HH:MM (24h) or add am/pm")
    if hour > 23 or minute > 59 or second > 59:
        raise ParseError(f"{text!r} is not a valid time of day")
    return time(hour, minute, second)


def parse_duration(text: str) -> timedelta:
    """Parse a relative offset like '+10m', '+1h30m', '+90s'."""
    raw = text.strip()
    if not raw.startswith("+"):
        raise ParseError(f"relative times start with '+', got {text!r}")
    match = _DURATION.match(raw[1:].replace(" ", ""))
    if not match or not any(match.groupdict().values()):
        raise ParseError(f"can't read duration {text!r}; try +10m, +1h30m or +45s")
    delta = timedelta(
        hours=int(match["h"] or 0), minutes=int(match["m"] or 0), seconds=int(match["s"] or 0)
    )
    if delta <= timedelta(0):
        raise ParseError("duration must be greater than zero")
    return delta


def humanize(delta: timedelta) -> str:
    """Format a duration compactly, e.g. '2h 5m' or '45s'."""
    total = max(0, int(delta.total_seconds()))
    days, rest = divmod(total, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, seconds = divmod(rest, 60)
    parts = [f"{days}d"] if days else []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if seconds and not (days or hours):
        parts.append(f"{seconds}s")
    return " ".join(parts) or "0s"
