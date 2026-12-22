"""Headless checks of the behaviours the requirements hope to see, on the sample config."""

import math
import statistics

import pytest

from party.config import load_config
from party.sim.person import Mode
from party.sim.sim import Simulation

DT = 1 / 30
SEEDS = (0, 1, 2)


def run(seed: int, seconds: float, on_step):
    sim = Simulation(load_config("sample_config.toml"), seed=seed)
    people = {p.name: p for p in sim.people}
    for _ in range(int(seconds / DT)):
        sim.step(DT)
        on_step(sim, people)
    return sim


def dist(sim, a, b):
    return math.hypot(a.x - b.x, a.y - b.y) / sim.world.diameter


@pytest.mark.parametrize("seed", SEEDS)
def test_heavy_drinkers_reach_bar_quickly(seed):
    reached = {}

    def watch(sim, people):
        for n in ("Alice", "Bob"):
            p = people[n]
            if n not in reached and sim.world.touching_bar(p.pos, p.radius, 0.6 * p.radius):
                reached[n] = sim.time

    run(seed, 15, watch)
    assert set(reached) == {"Alice", "Bob"}
    assert max(reached.values()) < 10


def test_enemies_stay_apart_and_friends_get_close():
    enemy, friend = [], []

    def watch(sim, people):
        if sim.time < 10:
            return
        c, d, a, b = (people[n] for n in ("Carl", "Diane", "Alice", "Bob"))
        if c.mode is d.mode is Mode.IN_ROOM:
            enemy.append(dist(sim, c, d))
        if a.mode is b.mode is Mode.IN_ROOM:
            friend.append(dist(sim, a, b))

    for seed in SEEDS:
        run(seed, 120, watch)
    assert sum(d < 4 for d in enemy) / len(enemy) < 0.1
    assert statistics.mean(enemy) > 2 * statistics.mean(friend)
    assert sum(d < 4 for d in friend) / len(friend) > 0.3


def test_nobody_stays_still_and_regulars_use_the_toilet():
    slow, visits = [], set()

    def watch(sim, people):
        for p in sim.people:
            if p.mode is Mode.IN_TOILET:
                visits.add(p.name)
            elif sim.time > 5:
                slow.append(p.speed < 0.1 * sim.params.max_speed)

    sim = run(1, 180, watch)
    assert sum(slow) / len(slow) < 0.15
    assert visits >= {p.name for p in sim.people if p.toilet_level >= 3}
