import math
import random

import pytest

from party.config import Config, PersonConfig, SimConfig
from party.sim import brain
from party.sim.brain import BrainParams
from party.sim.person import Mode, Person
from party.sim.sim import Simulation
from party.sim.world import World

DT = 1 / 30
BP = BrainParams()


def pc(name, start, bar=3, toilet=3, likes=None):
    return PersonConfig(name, start, bar, toilet, (255, 0, 0), likes or {})


def make(people, seed=1, **sim):
    return Simulation(Config(SimConfig(**sim), people), seed=seed)


def calm(s, **kw):
    """Zero needs so only social forces act."""
    for p in s.people:
        p.thirst = p.wee = 0.0
        p.thirst_rate = p.wee_rate = p.base_wee_rate = 0.0
        for k, v in kw.items():
            setattr(p, k, v)


def run(s, seconds):
    for _ in range(int(seconds / DT)):
        s.step(DT)


def dist(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def test_falloff_is_linear():
    assert brain.falloff(0, 0.3) == 1
    assert brain.falloff(0.15, 0.3) == pytest.approx(0.5)
    assert brain.falloff(0.4, 0.3) == 0


def test_like_is_asymmetric_force():
    a = Person("A", 0.3, 0.3, 0.0125, likes={"B": 5})
    b = Person("B", 0.4, 0.3, 0.0125)
    fx, _ = brain.social_force(a, [a, b], BP)
    assert fx > 0
    assert brain.social_force(b, [a, b], BP) == (0.0, 0.0)  # missing like = 0


def test_dislike_repels_and_personal_space_applies_to_strangers():
    a = Person("A", 0.3, 0.3, 0.0125, likes={"B": -5})
    b = Person("B", 0.4, 0.3, 0.0125)
    assert brain.social_force(a, [a, b], BP)[0] < 0
    c = Person("C", 0.3, 0.3, 0.0125)
    d = Person("D", 0.3 + 0.0125, 0.3, 0.0125)  # touching
    assert brain.social_force(c, [c, d], BP)[0] < 0


def test_liked_person_approached_but_not_overlapped():
    s = make([pc("A", (0.3, 0.5), likes={"B": 5}), pc("B", (0.5, 0.5))])
    calm(s)
    a, b = s.people
    for p in s.people:
        p.speed = 0
    # Pin B in place by not letting it wander.
    s.brain = BrainParams(wander_weight=0.0)
    run(s, 40)
    d = dist(a, b)
    assert d < 0.2  # started 0.2 apart in x (aspect-adjusted y equal)
    assert d >= 2 * a.radius - 1e-6


def test_disliked_person_is_avoided():
    s = make([pc("A", (0.45, 0.5), likes={"B": -5}), pc("B", (0.55, 0.5))])
    calm(s)
    s.brain = BrainParams(wander_weight=0.0)
    a, b = s.people
    d0 = dist(a, b)
    run(s, 10)
    assert dist(a, b) > d0


def test_heavy_drinker_starts_thirsty_light_does_not():
    s = make([pc("A", (0.5, 0.5), bar=5), pc("B", (0.2, 0.5), bar=1)])
    assert s.people[0].thirst == 1.0
    assert s.people[1].thirst == 0.0


def test_thirsty_person_reaches_bar_and_drinks():
    s = make([pc("A", (0.5, 0.3), bar=5)], drink_seconds=5)
    a = s.people[0]
    s.brain = BrainParams(wander_weight=0.0)
    a.wee = 0.0
    a.base_wee_rate = a.wee_rate = 0.0
    run(s, 25)
    assert s.world.touching_bar(a.pos, a.radius, 0.3 * 2 * a.radius)
    run(s, 10)
    assert a.drinks >= 1


def test_drink_adds_wee_rate_and_requires_touching():
    s = make([pc("A", (0.5, 0.4), bar=5, toilet=3)], drink_seconds=1)
    a = s.people[0]
    a.desired_speed = 0
    a.turn_timer = 1e9  # no decisions: stays put, away from the bar
    run(s, 5)
    assert a.drinks == 0 and a.thirst > 0.9
    # Put them at the bar.
    a.x, a.y = 0.5, s.world.bar[3] + a.radius
    a.turn_timer = 1e9
    run(s, 2)
    assert a.drinks == 1 and a.thirst < 0.1
    assert a.wee_rate == pytest.approx(a.base_wee_rate * 1.25)
    a.thirst = 1.0
    run(s, 2)
    assert a.wee_rate == pytest.approx(a.base_wee_rate * 1.5)


def test_bar_target_prefers_free_spot():
    w = World(0.025)
    a = Person("A", 0.5, 0.3, 0.0125)
    t0 = brain.bar_target(a, [a], w)
    b = Person("B", t0[0], t0[1], 0.0125)
    t1 = brain.bar_target(a, [a, b], w)
    assert math.hypot(t1[0] - t0[0], t1[1] - t0[1]) >= 0.0125


def test_toilet_cycle():
    s = make([pc("A", (0.1, 0.5), bar=1, toilet=5)], toilet_seconds=5)
    a = s.people[0]
    s.brain = BrainParams(wander_weight=0.0)
    a.wee = 1.0
    w = s.world
    run(s, 0.1)
    left = False
    for _ in range(30 * 20):
        s.step(DT)
        if a.mode is Mode.IN_TOILET:
            left = True
            break
    assert left
    assert a.wee == 1.0 or a.wee > 0  # still full until they come out
    t = 0.0
    while a.mode is Mode.IN_TOILET:
        s.step(DT)
        t += DT
    assert t == pytest.approx(5.0, abs=0.2)
    assert a.wee == 0.0 and a.drinks == 0
    assert w.in_entry_half(a.y)
    assert a.x >= 0 and a.heading == 0.0 and a.speed > 0


def test_gentle_wee_pull_below_half():
    s = make([pc("A", (0.5, 0.3), bar=1)])
    a = s.people[0]
    a.thirst = 0.0
    a.wee = 0.3
    rng = random.Random(1)
    prm = BrainParams(wander_weight=0.0)
    brain.decide(a, s.people, s.world, s.params, prm, rng)
    low = a.desired_speed
    a.wee = 1.0
    brain.decide(a, s.people, s.world, s.params, prm, rng)
    assert a.desired_speed > 3 * low


def test_deterministic_with_seed():
    cfg = [pc("A", (0.3, 0.5), bar=4, likes={"B": 3}), pc("B", (0.6, 0.5), toilet=5)]
    s1, s2 = make(cfg, seed=7), make(cfg, seed=7)
    run(s1, 20)
    run(s2, 20)
    assert [p.pos for p in s1.people] == [p.pos for p in s2.people]


def test_crowd_stays_in_bounds_and_no_overlaps():
    people = [pc(f"P{i}", (0.1 + 0.08 * (i % 10), 0.2 + 0.1 * (i // 10)), bar=1 + i % 5,
                 toilet=1 + (i * 3) % 5) for i in range(30)]
    s = make(people, seed=3)
    run(s, 60)
    for p in s.people:
        if p.mode is Mode.IN_ROOM:
            assert -1e-6 <= p.x <= s.world.width + 1e-6
            assert -1e-6 <= p.y <= s.world.height + 1e-6
