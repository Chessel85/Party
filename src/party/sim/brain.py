"""Per-turn decision making: a weighted sum of forces -> desired heading and speed."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from party.sim.person import Mode, Person
from party.sim.physics import PhysicsParams
from party.sim.world import World


@dataclass(frozen=True)
class BrainParams:
    social_range: float = 0.30  # room widths: attraction/repulsion fades to zero here
    personal_space: float = 1.5  # in diameters (centre to centre): hard repulsion below this
    personal_weight: float = 3.0  # strength of the personal-space repulsion at zero distance
    bar_weight: float = 2.0  # pull towards the bar at full thirst
    toilet_weight: float = 3.0  # pull towards the toilet at full need (grows with wee**2)
    wander_weight: float = 0.15  # random drift added every turn
    # Needs: level 3 => 1.0 after 120 s, i.e. one bar / toilet visit per ~2 minutes.
    need_rate_per_level: float = 1.0 / 360.0  # per second per level
    drink_wee_bonus: float = 0.25  # each drink adds this fraction of the default wee rate
    drink_threshold: float = 0.15  # must be at least this thirsty to drink
    bar_tolerance: float = 0.3  # in diameters: gap to the bar that still counts as touching
    bar_social_weight: float = 0.5  # how far (room widths) company at a bar spot sways the choice
    walk_speed_frac: float = 0.5  # speed (of max) when re-entering from the toilet


WANDER_BELOW = 0.1  # no influence stronger than this => the person is just drifting


def falloff(d: float, reach: float) -> float:
    """Strength of a social force at distance d: 1 at contact, 0 at `reach`.

    The only place the shape of the fall-off lives; swap it (e.g. 1/d^2) here.
    """
    return max(0.0, 1.0 - d / reach)


def _add(f: list[float], dx: float, dy: float, w: float) -> None:
    f[0] += dx * w
    f[1] += dy * w


def social_force(p: Person, others: list[Person], prm: BrainParams) -> tuple[float, float]:
    f = [0.0, 0.0]
    ps = prm.personal_space * 2 * p.radius
    for o in others:
        if o is p or o.mode is not Mode.IN_ROOM:
            continue
        dx, dy = o.x - p.x, o.y - p.y
        d = math.hypot(dx, dy)
        if d < 1e-9:
            continue
        ux, uy = dx / d, dy / d
        like = p.likes.get(o.name, 0)
        if like:
            _add(f, ux, uy, like / 5.0 * falloff(d, prm.social_range))
        if d < ps:  # applies to every pair; keeps people from piling up
            _add(f, -ux, -uy, prm.personal_weight * (1.0 - d / ps))
    return f[0], f[1]


def dominant_social(p: Person, others: list[Person], prm: BrainParams) -> tuple[float, str | None]:
    """The strongest like/dislike pull on p: (strength, name); name is None if there is none."""
    best, who = 0.0, None
    for o in others:
        if o is p or o.mode is not Mode.IN_ROOM:
            continue
        like = p.likes.get(o.name, 0)
        if not like:
            continue
        d = math.hypot(o.x - p.x, o.y - p.y)
        s = like / 5.0 * falloff(d, prm.social_range)
        if abs(s) > abs(best):
            best, who = s, o.name
    return best, who


def bar_target(
    p: Person, others: list[Person], world: World, prm: BrainParams | None = None
) -> tuple[float, float]:
    """Best free spot touching the bar (the front edge, or either end).

    "Best" is the nearest, adjusted so spots beside someone disliked look further away and
    spots beside someone liked look closer.
    """
    prm = prm or BrainParams()
    x0, y0, x1, y1 = world.bar
    r, d = p.radius, 2 * p.radius
    cands: list[tuple[float, float]] = []
    n = max(1, int((x1 - x0) / d))
    for i in range(n + 1):
        cands.append((x0 + (x1 - x0) * i / n, y1 + r))
    cands.append((x0 - r, y1 / 2 if y1 / 2 >= r else r))
    cands.append((x1 + r, y1 / 2 if y1 / 2 >= r else r))

    def dist(c: tuple[float, float]) -> float:
        cost = math.hypot(c[0] - p.x, c[1] - p.y)
        for o in others:
            like = p.likes.get(o.name, 0)
            if like and o is not p and o.mode is Mode.IN_ROOM:
                near = falloff(math.hypot(o.x - c[0], o.y - c[1]), prm.social_range)
                cost -= like / 5.0 * near * prm.bar_social_weight
        return cost

    def free(c: tuple[float, float]) -> bool:
        return all(
            o is p or o.mode is not Mode.IN_ROOM or math.hypot(o.x - c[0], o.y - c[1]) >= 0.9 * d
            for o in others
        )

    free_cands = [c for c in cands if free(c)]
    return min(free_cands or cands, key=dist)


def toilet_target(p: Person, world: World) -> tuple[float, float]:
    """Just outside the wall, level with the middle of the exit half of the gap."""
    return -p.radius, (world.gap_y0 + world.gap_mid) / 2


def _pull(p: Person, target: tuple[float, float], weight: float) -> tuple[float, float]:
    dx, dy = target[0] - p.x, target[1] - p.y
    d = math.hypot(dx, dy)
    if d < 1e-9:
        return 0.0, 0.0
    scale = min(1.0, d / (2 * p.radius))  # ease off when arriving, to avoid jitter
    return dx / d * weight * scale, dy / d * weight * scale


def decide(
    p: Person,
    people: list[Person],
    world: World,
    phys: PhysicsParams,
    prm: BrainParams,
    rng: random.Random,
) -> tuple[str, str | None]:
    """Recompute p's desired heading and speed (called once per turn).

    Returns why, as the strongest single influence: ("bar"|"toilet"|"friend"|"enemy"|"wander", name).
    """
    fx, fy = social_force(p, people, prm)
    strengths = {"bar": 0.0, "toilet": 0.0}
    soc, soc_who = dominant_social(p, people, prm)

    if p.thirst > 0:
        bx, by = _pull(p, bar_target(p, people, world, prm), prm.bar_weight * min(1.0, p.thirst))
        fx, fy = fx + bx, fy + by
        strengths["bar"] = math.hypot(bx, by)
    if p.wee > 0:
        tx, ty = _pull(p, toilet_target(p, world), prm.toilet_weight * min(1.0, p.wee) ** 2)
        fx, fy = fx + tx, fy + ty
        strengths["toilet"] = math.hypot(tx, ty)

    a = rng.uniform(-math.pi, math.pi)
    fx += math.cos(a) * prm.wander_weight
    fy += math.sin(a) * prm.wander_weight

    mag = math.hypot(fx, fy)
    if mag > 1e-9:
        p.desired_heading = math.atan2(fy, fx)
    p.desired_speed = phys.max_speed * min(1.0, mag)

    top = max(strengths, key=strengths.get)
    if abs(soc) >= strengths[top] and abs(soc) > WANDER_BELOW:
        return ("friend" if soc > 0 else "enemy"), soc_who
    if strengths[top] > WANDER_BELOW:
        return top, None
    return "wander", None
