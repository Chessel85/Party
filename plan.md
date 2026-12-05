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

## Remaining assumptions (tell me if wrong)
- Default tunables (ranges, force weights, turn rate 120°/s) will be set by me and exposed in config for tuning.
- Person diameter ≈ 2.5% of room width.
