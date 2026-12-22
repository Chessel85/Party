# Party

A fun simulation of a party where attendees like and dislike each other, which affects how they
move around the room. A bar and a toilet add further pull. See `plan.md` for the design.

```
uv run party sample_config.toml            # fullscreen, Esc quits
uv run party sample_config.toml --windowed # 1280x720 window for development
uv run party sample_config.toml --headless --duration 120   # no display, full speed
```

## Download for Windows

Get the zip from the [latest release](https://github.com/Chessel85/Party/releases/latest), extract it
and double-click `Run party.bat`. Nothing needs installing. To build the zip yourself:

```
uv run --with pyinstaller python packaging/build_zip.py
```

## Config

See `sample_config.toml`. Likes range -5..5 (missing = 0, and likes are asymmetric); `bar` and
`toilet` range 1..5; optional `gender = "female"` or `"male"` only picks pronouns in reports (left out = "them"); `start` is a fraction of the room, (0,0) top-left to (1,1) bottom-right.
Maximum 50 people.

## What to expect

- Heavy drinkers (`bar = 5`) start thirsty and head straight for the bar.
- Likes pull people together, dislikes push them apart; when choosing a spot at the bar people
  prefer to stand near friends and away from enemies, so feuding pairs drink at opposite ends.
- Needs build at about `level / 360` per second, so level 3 means roughly one bar and one toilet
  visit every two minutes. Each drink raises the wee rate by 25% of the default until the next
  toilet visit.
- Nobody is ever told to stand still; a small wander term and the competing pulls keep everyone moving.

## Tuning

Defaults live in `BrainParams` (`src/party/sim/brain.py`: ranges, force weights, need rates) and
`PhysicsParams` (`src/party/sim/physics.py`: speeds, turn rate, bounce). `tests/test_scenarios.py`
checks the behaviours above headlessly, so re-run `uv run pytest` after changing any of them.

## Logs and reports

Every run writes an event log, `logs/party-YYYYMMDD-HHMMSS.jsonl` (one JSON event per line, people
named, times in seconds), and when it ends (Esc, `--duration N`, or `duration_seconds` under `[sim]`)
a report: `reports/party-<stamp>.md`, converted to `.html` with [pandoc](https://pandoc.org) if it is
on the PATH. The full paths are printed to the console. If pandoc is missing, the Markdown is still
written and a message says so.

```
uv run party sample_config.toml --seed 7 --duration 120   # reproducible run
uv run party report logs/party-20260101-120000.jsonl      # rebuild a report from a log
uv run party ... --no-report                              # log only
```

The report has the start time and duration, a table of needs and strongest likes/dislikes, a
chronological summary of the party, and a first-person review for each person. See
`docs/sample-report.html`. `logs/` and `reports/` are git-ignored.
