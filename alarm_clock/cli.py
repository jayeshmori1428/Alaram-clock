"""Command-line interface: alarm add | list | remove | run."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, List, Optional

from .models import Repeat, next_date_for
from .parsing import ParseError, humanize, parse_clock, parse_duration
from .runner import Ringer, Runner
from .store import ENV_VAR, AlarmStore, StoreError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="alarm",
        description="A terminal alarm clock. Add alarms, then keep `alarm run` open to hear them.",
    )
    parser.add_argument(
        "--file", type=Path, default=None,
        help=f"alarm file (default: ${ENV_VAR} or ~/.alarm_clock.json)",
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    add = sub.add_parser("add", help="add an alarm")
    add.add_argument("time", help="07:30, 7:30pm, 6am, or relative +10m / +1h30m / +45s")
    add.add_argument("-l", "--label", default="", help="text shown when it rings")
    add.add_argument(
        "-r", "--repeat", default=Repeat.ONCE.value,
        choices=[r.value for r in Repeat], help="default: once",
    )

    sub.add_parser("list", help="show alarms and when they ring next")

    remove = sub.add_parser("remove", help="delete an alarm by id")
    remove.add_argument("id", type=int)

    run = sub.add_parser("run", help="run the clock in this terminal until Ctrl+C")
    run.add_argument("--snooze", type=int, default=5, metavar="MIN", help="snooze length (default 5)")
    run.add_argument("--grace", type=int, default=5, metavar="MIN",
                     help="ring late alarms up to this many minutes late, else report missed (default 5)")
    run.add_argument("--no-sound", action="store_true", help="don't ring the terminal bell")
    return parser


def cmd_add(args: argparse.Namespace, store: AlarmStore, now: datetime) -> int:
    repeat = Repeat(args.repeat)
    text = args.time.strip()
    if text.startswith("+"):
        if repeat is not Repeat.ONCE:
            raise ParseError("relative times (+10m) can only be used for one-off alarms")
        when = now + parse_duration(text)
        at, on_date = when.time(), when.date()
    else:
        at = parse_clock(text)
        on_date = next_date_for(at, now) if repeat is Repeat.ONCE else None
    alarm = store.add(at=at, repeat=repeat, label=args.label, on_date=on_date)
    nxt = alarm.next_trigger(now)
    assert nxt is not None
    print(f"Added alarm #{alarm.id} at {alarm.time_text} ({repeat.value}) - "
          f"rings {nxt:%a %d %b %H:%M:%S}, in {humanize(nxt - now)}.")
    return 0


def cmd_list(store: AlarmStore, now: datetime) -> int:
    alarms = store.load()
    if not alarms:
        print("No alarms. Add one with: alarm add 07:30 -l \"Wake up\"")
        return 0
    rows = [("ID", "TIME", "REPEAT", "STATUS", "NEXT RING", "LABEL")]
    for a in sorted(alarms, key=lambda a: (not a.enabled, a.next_trigger(now) or datetime.max)):
        nxt = a.next_trigger(now)
        rows.append((
            str(a.id), a.time_text, a.repeat.value, a.status,
            f"{nxt:%a %H:%M} (in {humanize(nxt - now)})" if nxt else "-",
            a.label,
        ))
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    for row in rows:
        print("  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip())
    return 0


def main(argv: Optional[List[str]] = None, clock: Callable[[], datetime] = datetime.now) -> int:
    args = build_parser().parse_args(argv)
    store = AlarmStore(args.file)
    now = clock().replace(microsecond=0)
    try:
        if args.command == "add":
            return cmd_add(args, store, now)
        if args.command == "list":
            return cmd_list(store, now)
        if args.command == "remove":
            if store.remove(args.id):
                print(f"Removed alarm #{args.id}.")
                return 0
            print(f"error: no alarm with id {args.id}", file=sys.stderr)
            return 1
        if args.command == "run":
            if args.snooze < 1 or args.grace < 0:
                raise ParseError("--snooze must be >= 1 and --grace >= 0")
            runner = Runner(
                store, clock=clock, ringer=Ringer(sound=not args.no_sound),
                grace=timedelta(minutes=args.grace), snooze=timedelta(minutes=args.snooze),
            )
            try:
                runner.run_forever()
            except KeyboardInterrupt:
                print("\nStopped.")
            return 0
    except (ParseError, StoreError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 2  # unreachable: argparse enforces a command
