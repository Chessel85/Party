"""Create the initial people from a Config."""

from __future__ import annotations

import math
import random

from party.config import Config
from party.sim.person import Person
from party.sim.world import World


def _valid(i: int, pos: tuple[float, float], placed: list[Person], world: World, r: float) -> bool:
    x, y = pos
    if not (r <= x <= world.width - r and r <= y <= world.height - r):
        return False
    if world.bar_contact(pos, r) is not None:
        return False
    return all(math.hypot(o.x - x, o.y - y) >= 2 * r for o in placed)


def spawn_people(cfg: Config, world: World, rng: random.Random) -> list[Person]:
    """Place people at their configured starts; re-randomise any that would overlap."""
    r = world.diameter / 2
    people: list[Person] = []
    for i, pc in enumerate(cfg.people):
        pos = world.from_fraction(*pc.start)
        pos = (min(max(pos[0], r), world.width - r), min(max(pos[1], r), world.height - r))
        tries = 0
        while not _valid(i, pos, people, world, r):
            tries += 1
            if tries > 10_000:
                raise RuntimeError("could not find room for everyone at the start")
            pos = (rng.uniform(r, world.width - r), rng.uniform(r, world.height - r))
        heading = rng.uniform(-math.pi, math.pi)
        people.append(
            Person(
                name=pc.name, x=pos[0], y=pos[1], radius=r, color=pc.color,
                heading=heading, desired_heading=heading,
                bar_level=pc.bar, toilet_level=pc.toilet, likes=dict(pc.likes), gender=pc.gender,
            )
        )
    return people
