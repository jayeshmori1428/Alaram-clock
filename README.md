# Alarm Clock (Python CLI)

A small terminal alarm clock built as a 30-minute exercise. It supports one-off and repeating alarms,
relative times (`+10m`) and snooze. It also handles late or missed alarms correctly (for example after the laptop sleeps).
It uses only the Python standard library: no dependencies and no database.

> The requirements, design decisions and the plan I made with AI **before** coding are in
> [`docs/PLAN.md`](docs/PLAN.md).

## Quick start

Requires Python 3.8+.

```bash
git clone https://github.com/jayeshmori1428/Alaram-clock.git
cd Alaram-clock

python -m alarm_clock add +10s -l "Demo"          # one-off, 10 seconds from now
python -m alarm_clock add 7:00am -r weekdays -l "Wake up"
python -m alarm_clock list
python -m alarm_clock run                          # keep this open; Ctrl+C to quit
```

You can also run `pip install -e .`, which gives you an `alarm` command (`alarm add 07:30`, `alarm run` and so on).

## Commands

| Command | What it does |
|---|---|
| `add TIME [-l LABEL] [-r once\|daily\|weekdays\|weekends]` | Add an alarm. TIME can be `07:30`, `7:30pm`, `6am`, `23:05:10`, or relative `+10m`, `+1h30m`, `+45s`. |
| `list` | Show alarms, their status (`on`, or `done` for a fired one-off) and when each next rings. |
| `remove ID` | Delete an alarm. |
| `run [--snooze MIN] [--grace MIN] [--no-sound]` | Run the clock in this terminal. When an alarm rings, press **Enter** to dismiss or **s** to snooze. |

Global option: `--file PATH` (or the env var `ALARM_CLOCK_FILE`) chooses the alarm file. The default is `~/.alarm_clock.json`.

## Behaviour worth knowing

- **One-off alarms** at a time that has already passed today are set for tomorrow. After one rings, it is marked `done`.
- **Late alarms:** if the machine was asleep, an alarm rings late as long as it is within `--grace` minutes (5 by default).
  Beyond that it is reported as *missed* instead of going off at an unexpected time.
- **Alarms due before `run` starts don't ring.** Starting the clock never sets off a backlog.
- **Live updates:** `alarm add` in a second terminal is picked up by a running `alarm run` within a second.
- **Safe storage:** writes are atomic. A corrupted file produces a clear error and is never silently wiped.

## Design

```
alarm_clock/
  models.py   Alarm + Repeat; pure next_trigger(after) logic, no clock and no I/O
  parsing.py  time and duration parsing with friendly errors
  store.py    JSON persistence (atomic writes)
  runner.py   tick(now): checks the interval (last_check, now] for due alarms, plus snooze
  cli.py      argparse front end
```

The runner checks an **interval** instead of "is it 07:00 right now?". A slow tick, a sleeping laptop
or a prompt waiting for input therefore can't skip an alarm, and the same occurrence can't ring twice. The clock,
prompt and ringer are injected, so all time-based behaviour is tested with fixed datetimes and no `sleep`.

## Tests

```bash
python -m unittest -v
```

41 tests cover parsing edge cases (12am/12pm, invalid input), repeat rules (Friday to Monday for weekdays),
storage (corrupt files, ID reuse), the runner (exact-time ring, grace, missed, snooze, clock going
backwards, alarms added while running) and the CLI end to end.

## Deliberately out of scope

A background daemon or service, audio files, time zone and DST handling (alarms use local wall-clock time),
custom weekday sets, editing alarms in place, and locking for simultaneous writers. See `docs/PLAN.md` for the reasoning.
