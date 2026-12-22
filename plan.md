# Party – Implementation Plan (v1)

## Decisions (from questions.csv)
- Python 3.14 (installed), managed with **uv** (`pyproject.toml`, `uv run party`). Windows only.
- **pygame-ce** for display (pygame API; verify wheel for 3.14 at setup, else pin Python 3.13 via uv).
- Config: **TOML**. Likes are asymmetric; missing = 0. Positions are fractions, (0,0) top-left, (1,1) bottom-right.
- Only key: **Esc** quits. No names drawn; each person has a unique colour (config or auto).
- Max 50 people. Overlapping start positions are re-randomised until none overlap.
- Nobody is forced to leave the bar or stay at it; only touching the bar lets them drink. Stationary is fine.
- A buffet (extra attractor) is a later feature – design the "attractor" concept generally so it is easy to add.

## Layout
```
party/
  pyproject.toml, README.md, LICENSE(MIT), sample_config.toml
  src/party/
    config.py      load + validate TOML -> dataclasses
    sim/
      world.py     room, bar, toilet geometry (units: room width = 1.0 scaled by aspect)
      person.py    state: pos, heading, speed, thirst, wee, wee_rate, mode (IN_ROOM/DRINKING/IN_TOILET)
      brain.py     per-turn desire: weighted sum of forces -> target heading & speed
      physics.py   per-frame steering/accel, crowd slowdown, wall/bar/person collisions
      sim.py       Simulation.step(dt): turn timer, needs, toilet cycle, drinking
    ui/
      app.py       pygame loop, 30 fps, fullscreen, Esc
      draw.py      room, bar, toilet gap, person circle + eyes (look along heading)
    __main__.py
  tests/           pytest, headless (sim has no pygame import)
```

## Model
**Per frame (30fps, dt≈1/30):** steer heading toward desired heading (max turn rate), change speed toward desired speed (max accel), speed capped by crowd factor and proximity to walls/bar; integrate; resolve collisions.
**Per turn (config `turn_seconds`, default 1.0):** brain recomputes desired heading/speed:
- Social: for each other person B, force on A = like(A,B) × g(d). Linear fall-off to a range R. Attraction has a personal-space distance below which a strong short-range repulsion (any pair) takes over to prevent overlap. Dislike (negative) = repulsion. Fall-off function is a single swappable function (later 1/d²).
- Bar: pull toward the nearest free bar point, weight ∝ thirst × bar_liking-scaled factor. Heavy drinkers start thirsty → head to bar at t=0.
- Toilet: pull toward the exit half of the gap, weight ∝ wee need (gentle until ~0.5).
- Small random wander term. Desired speed = |sum| clipped to max speed.
**Needs:** typical ≈ one bar and one toilet visit per ~2 min at level 3; rate = level × base (base constants in config, tunable). Each drink adds +25% of default wee rate (stacking), reset after toilet. Needs capped at 1.0 for weighting.
**Drinking:** touching the bar (contact tolerance) accumulates 10 s drinking time (config) → thirst=0, wee rate bump. Stops accumulating if not touching; no pinning force.
**Toilet:** Toilet gap on left wall near bottom, ~3 diameters tall. Top half = exit: centre crossing the wall removes person for 15 s (config). Bottom half = entry: person re-appears at wall moving left→right at walking pace. If someone is in the way they simply collide (per Q12); no waiting logic. Wee need → 0 on leaving.
**Collisions:** equal masses, restitution 0.5 along the normal (50% momentum loss); walls/bar likewise; approach slowdown near obstacles.
**Bar:** top wall, centred, 50% width, depth = 1 person diameter, so a person fits at either end.

## Config (TOML) sketch
```toml
[sim]  turn_seconds=1.0  drink_seconds=10  toilet_seconds=15  person_diameter=0.025
[[person]] name="Alice" start=[0.3,0.5] bar=5 toilet=2 color="#e6194b"
  [person.likes] Bob=5  Carl=-4
```
Validation: unique names, likes refer to known names, ranges (likes −5..5, bar/toilet 1..5), ≤50 people, starts in 0..1.

## Milestones
1. Repo/uv scaffold, config loader + validation + tests, sample_config.toml (≈10 people: heavy drinkers, feuding pair, love triangle).
2. Sim core: geometry, kinematics, collisions (+tests).
3. Brain forces, needs, drinking, toilet cycle (+tests).
4. pygame UI: fullscreen, draw, eyes, 30fps.
5. Tuning against the "hoped-to-see" scenarios in the requirements; README.
6. Later: buffet attractor, installer.
7. Simulation log and report (see below). **Done.**

## Remaining assumptions (tell me if wrong)
- Default tunables (ranges, force weights, turn rate 120°/s) will be set by me and exposed in config for tuning.
- Person diameter ≈ 2.5% of room width.

## Milestone 7 – Activity log and per-simulation report
Source: "Additional requirements 1". The user is blind, so the report is their only view of the party. Everything the
app tells them (where the report is, errors) must be printed as plain text to the console, never only shown on screen.

### Deliverables
1. **Event log** written during the run (`logs/party-YYYYMMDD-HHMMSS.jsonl`, one JSON event per line, plus a header line
   with config, seed, start time). Sim stays pygame-free; logging is an optional observer passed to `Simulation`.
2. **Report generator** `party report <log>` (also run automatically when a sim ends) -> `reports/party-<stamp>.md`,
   then `pandoc` converts it to `.html` (standalone, with title and language so screen readers handle it well).
3. **Pandoc handling**: find `pandoc` on PATH; if missing, still write the .md and print a clear message.
4. Console prints the full paths of the .md and .html on exit.

### Events logged (sim time, person, details)
- `start`: initial positions, needs, all likes.
- `bar_arrive` / `bar_leave` (touching bar start/stop, with bar position along its length); `drink` (completed).
- `toilet_exit` / `toilet_return`.
- `collision` (person-person, with names; wall/bar bumps not logged).
- `proximity` start/end: pairs within a "chatting" distance for >= a few seconds (hysteresis to avoid flicker),
  with each person's like for the other.
- `snapshot` every ~2 s: positions, mode, thirst, wee (cheap; lets the report derive "went to X", "moved away from Y").
- `end`: duration, final state.

### Report contents (per requirements)
1. Start date/time and duration (wall-clock start; duration = sim time).
2. Table: person | drink need | wee need | two most liked | two most disliked. "Need" = the config levels (1-5) plus final
   thirst/wee in brackets. Ties broken by name order; people with fewer than two non-zero likes show "-".
3. **Party summary**: chronological narrative built from events (rule-based text templates, e.g. "At the start Gus and
   John went straight to the bar", "X and Y got chatting until Z came over, at which point X left for the bar").
4. **Per-person review**, first person: start position, who was nearby and liked/disliked, where they went and why
   (inferred from the dominant force at the time: bar, toilet, friend, enemy), chats started/broken and by whom,
   toilet trips and any collisions ("bumped into Jack as he came out").
5. Start positions shown as the user's examples do (e.g. 65, 80 = percent of room width/height).

### Approach
- Narrative generation is deterministic templates over derived "episodes" (chats, bar visits, toilet trips, avoidance
  moves). Also log the brain's dominant force per person each turn so "why" is recorded rather than guessed.
- The user said they will ask me to review the log and write the report, so the log must be readable: keep it compact,
  named people (not indexes), human-readable times (mm:ss). The generator gives a baseline; I can improve prose on request.
- Headless mode `--headless --duration N` runs the sim without pygame at full speed so reports can be produced and tested
  without a display (also useful for me to verify behaviour since I can see nothing the user can't).
- Run length: sim ends on Esc (as now) or after optional `duration_seconds` in config/CLI; report written on either.

### Tasks
1. `sim/events.py`: event dataclasses + `EventLog` observer; hooks in `sim.py`/`physics.py` (collisions) and brain (dominant force).
2. Episode detection (proximity chats with hysteresis, bar visits) in `report/episodes.py`.
3. `report/build.py`: md writer (table, summary, per-person); `report/render.py`: pandoc call + fallbacks.
4. CLI: `--headless`, `--duration`, `--no-report`, `party report <log>`; Esc ends and writes report; console path output.
5. Tests: log round-trip, episode detection on scripted scenarios, report contains all required sections, pandoc-missing path.
6. README section on reports; sample report committed under `docs/` for sighted friends.

### Assumptions (tell me if wrong)
- Logs/reports go in `logs/` and `reports/` beside where the app is run; both git-ignored.
- "Need for drink / wee" in the table means the config levels 1-5.
- "Most attracted/repelled" come from the config likes (not behaviour); missing likes count as 0.
