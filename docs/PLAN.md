# Alarm Clock CLI: Requirements, Design and Plan

Written before coding, with an AI assistant. The AI drafted. I questioned, cut scope and made the final calls.
Time box: 30 minutes in total.

## 1. Problem definition

The brief is "an alarm clock as a Python CLI. No web UI, no database." There is no spec, so the first job is
to decide what an alarm clock has to do to be useful from a terminal.

**User story:** As someone working in a terminal, I want to set one or more alarms (one-off or repeating),
see them, remove them, and have them ring reliably. I also want to be able to snooze.

### Questions I asked, and the answers I chose

| Question | Decision | Why |
|---|---|---|
| Should alarms persist after the terminal closes? | Yes. They live in a small JSON file (`~/.alarm_clock.json`, or set `ALARM_CLOCK_FILE`). | A clock that forgets alarms is a timer. A JSON file is config, not a database. |
| Does the app need to run as a background daemon? | No. `alarm run` runs in the foreground and rings in that terminal. | A cross-platform daemon (systemd, launchd or Windows services) would not fit in 30 minutes. Running in the foreground is honest and testable. |
| What time formats should it accept? | `07:30`, `7:30pm`, `6am`, `07:30:15`, plus relative `+10m`, `+1h30m` and `+90s`. | These cover how people actually type times. A bare `7` is rejected as ambiguous. |
| Which repeat modes? | `once`, `daily`, `weekdays` and `weekends`. | These cover most real use. Custom day sets are a later feature. |
| What happens if the laptop sleeps through an alarm? | If the alarm is at most 5 minutes late (the grace period, configurable), it rings late. Otherwise it is reported as **missed**. | Ringing at 11:00 for a 07:00 alarm is worse than saying it was missed. |
| What happens to alarms that were due before `run` started? | They do not ring. | Starting the runner should not set off a backlog. |
| What sound does it make? | The terminal bell (`\a`) plus a banner. `--no-sound` turns the bell off. | No audio dependencies, and it works on Windows, macOS and Linux. |
| Can alarms be added while `run` is running? | Yes. The runner reloads the file on every tick. | Lets one terminal run the clock while another manages alarms. |

### Out of scope (deliberately)
Daemon or background service, audio files, time zones and DST edge cases (alarms use local wall-clock time),
custom weekday sets, editing an alarm in place (remove it and add it again), and concurrent-write locking.

## 2. Design

```
alarm_clock/
  models.py   Alarm + Repeat, and the pure function next_trigger(after) -> datetime | None
  parsing.py  parse_clock("7:30pm") -> time, parse_duration("+1h30m") -> timedelta
  store.py    AlarmStore: JSON load/save (atomic write), add/remove/update
  runner.py   Runner.tick(now): decides what rings, what is missed and what snoozes. Ringer does the output.
  cli.py      argparse front end: add | list | remove | run
```

**Key decisions**
- **Keep the logic pure, and the input and output at the edges.** All the "when does it ring" logic is in
  `Alarm.next_trigger`, with no clock and no I/O. The runner takes `now` as an argument, and the clock,
  prompt and ringer are injected. This makes the time-dependent behaviour testable without `sleep`
  or mocking `datetime`.
- **Detect due alarms over an interval, not with equality checks.** Each tick asks: "did this alarm have an
  occurrence in `(last_check, now]`?" This cannot skip an alarm when a tick is late (slow terminal, laptop
  sleep, or a blocking prompt), and it never rings the same occurrence twice.
- **Make one-off alarms resolve to a concrete date when they are created.** `add 07:00` at 08:00 means
  tomorrow at 07:00. After a one-off alarm fires or is missed, it is disabled (shown as `done`), not deleted,
  so `list` still shows what happened.
- **Write atomically.** Writes go to a temporary file followed by `os.replace`, so a crash never leaves a half-written file.
  A corrupt file is an error with a clear message. It is never silently reset, which would lose the user's alarms.
- **Use only the standard library.** There is nothing to install, and tests use `unittest`.

## 3. Implementation plan (30 minutes)

| Minutes | Step | Done when |
|---|---|---|
| 0-5 | Refine requirements and design with AI (this document) | Scope and the out-of-scope list are written |
| 5-10 | `models.py` + `parsing.py` + their tests | `next_trigger` covers once/daily/weekdays/weekends; the parser rejects bad input |
| 10-15 | `store.py` + tests | Round trip, IDs, corrupt-file error |
| 15-22 | `runner.py` + tests | Rings on time, missed after grace, snooze, startup backlog ignored, one-off disabled |
| 22-26 | `cli.py` + tests | `add`/`list`/`remove` work end to end against a temporary file |
| 26-30 | Manual demo, README, commit | `alarm add +10s` then `alarm run` rings on screen |

## 4. Validation strategy
- **Unit tests** for pure logic, using fixed datetimes (Monday 2026-12-14 is the anchor). The tests cover the edges:
  exactly on the minute, Friday to Monday for weekdays, a time already passed today, and midnight/noon with am/pm.
- **Runner tests** drive `tick(now)` with explicit times. Nothing sleeps, so the suite runs in under a second.
- **CLI tests** call `main(argv, clock=...)` against a temporary file and check the output and exit codes.
- **Manual smoke test** in a real terminal: `python -m alarm_clock add +10s -l test`, then `python -m alarm_clock run`.

## 5. Reviewing the AI's output: what to check
- Does `next_trigger` use a strict `>`, and does the runner use `<=`? An off-by-one here means
  double rings or missed rings.
- What happens to a one-off alarm that is snoozed and then disabled? (The snooze is held in memory, so it still rings. Correct.)
- Is the output plain ASCII? Windows `cp1252` consoles can crash on characters like an em dash.
- Is there any code path that could wipe the user's alarm file?
