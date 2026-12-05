import math
import random

import pytest

from party.config import Config, PersonConfig, SimConfig
from party.sim import physics
from party.sim.person import Person
from party.sim.physics import PhysicsParams
from party.sim.sim import Simulation
from party.sim.spawn import spawn_people
from party.sim.world import World

DT = 1 / 30
PRM = PhysicsParams()


def world():
    return World(0.025)


def person(x, y, **kw):
    return Person(name="p", x=x, y=y, radius=0.0125, **kw)


def run(people, w, seconds):
    for _ in range(int(seconds / DT)):
        physics.step(people, w, PRM, DT)


def test_world_geometry():
    w = world()
    assert w.height == pytest.approx(0.5625)
    assert w.bar == (0.25, 0.0, 0.75, 0.025)
    assert w.gap_y1 - w.gap_y0 == pytest.approx(0.075)
    assert w.in_exit_half(w.gap_y0 + 0.01) and w.in_entry_half(w.gap_y1 - 0.01)
    assert not w.in_gap(0.1)


def test_speed_accelerates_and_caps():
    w = world()
    p = person(0.5, 0.3, desired_speed=1.0)
    run([p], w, 0.1)
    assert 0 < p.speed < PRM.max_speed
    run([p], w, 0.5)
    assert p.speed <= PRM.max_speed + 1e-9


def test_turn_rate_limited():
    w = world()
    p = person(0.5, 0.3, desired_heading=math.pi / 2)
    physics.step([p], w, PRM, 0.5)
    assert p.heading == pytest.approx(PRM.turn_rate * 0.5)
    run([p], w, 2)
    assert p.heading == pytest.approx(math.pi / 2)


def test_turns_the_short_way_round():
    w = world()
    p = person(0.5, 0.3, heading=math.radians(170), desired_heading=math.radians(-170))
    physics.step([p], w, PRM, DT)
    assert math.degrees(p.heading) > 170 or math.degrees(p.heading) < -170


def test_wall_bounce_loses_half_normal_speed():
    w = world()
    p = person(0.011, 0.3, heading=math.pi, speed=0.1, desired_heading=math.pi)
    physics.resolve_collisions([p], w, PRM)
    assert p.x >= p.radius - 1e-9
    assert p.vel[0] == pytest.approx(0.05)


def test_person_stays_inside_room():
    w = world()
    people = [person(0.9, 0.5, heading=0.3, desired_heading=0.3, desired_speed=1.0),
              person(0.5, 0.5, heading=-2, desired_heading=-2, desired_speed=1.0)]
    run(people, w, 60)
    for p in people:
        assert p.radius - 1e-6 <= p.x <= w.width - p.radius + 1e-6
        assert p.radius - 1e-6 <= p.y <= w.height - p.radius + 1e-6


def test_bar_blocks_person():
    w = world()
    p = person(0.5, 0.2, heading=-math.pi / 2, desired_heading=-math.pi / 2, desired_speed=1.0)
    run([p], w, 10)
    assert w.bar_gap(p.pos, p.radius) >= -1e-6


def test_person_fits_beside_bar_end():
    w = world()
    p = person(0.2, 0.0125, heading=0.0, desired_heading=0.0, desired_speed=0.0)
    assert w.contacts(p.pos, p.radius) == [] or all(c.penetration < 1e-9 for c in w.contacts(p.pos, p.radius))
    # a person can stand with their edge touching the bar's end at the top wall
    q = person(0.25 - 0.0125, 0.0125)
    assert w.bar_contact(q.pos, q.radius) is None


def test_approach_slows_near_wall():
    w = world()
    far = person(0.5, 0.3, heading=math.pi, speed=0.1)
    near = person(0.05, 0.3, heading=math.pi, speed=0.1)
    assert physics.speed_cap(near, [near], w, PRM) < physics.speed_cap(far, [far], w, PRM)
    leaving = person(0.05, 0.3, heading=0.0, speed=0.1)
    assert physics.speed_cap(leaving, [leaving], w, PRM) == pytest.approx(PRM.max_speed)


def test_toilet_gap_has_no_wall():
    w = world()
    y = w.gap_mid
    assert w.contacts((0.005, y), 0.0125) == []
    assert w.contacts((0.005, 0.2), 0.0125) != []


def test_crowd_slows():
    w = world()
    p = person(0.5, 0.3)
    crowd = [p] + [person(0.5 + 0.02 * i, 0.32) for i in range(1, 5)]
    assert physics.speed_cap(p, crowd, w, PRM) < physics.speed_cap(p, [p], w, PRM)


def test_head_on_collision_equal_masses():
    w = world()
    a = person(0.5, 0.3, heading=0.0, speed=0.1)
    b = person(0.5 + 0.0249, 0.3, heading=math.pi, speed=0.1)
    physics.resolve_collisions([a, b], w, PRM)
    # relative normal speed 0.2 -> 0.1; each rebounds at 0.05
    assert a.vel[0] == pytest.approx(-0.05, abs=1e-6)
    assert b.vel[0] == pytest.approx(0.05, abs=1e-6)
    assert math.hypot(a.x - b.x, a.y - b.y) >= 0.025 - 1e-9


def test_people_do_not_overlap_when_crowded():
    w = world()
    rng = random.Random(1)
    people = []
    for i in range(30):
        h = rng.uniform(-math.pi, math.pi)
        people.append(person(rng.uniform(0.4, 0.6), rng.uniform(0.2, 0.4), heading=h,
                             desired_heading=math.pi / 2, desired_speed=1.0))
    run(people, w, 20)
    worst = min(math.hypot(a.x - b.x, a.y - b.y) for i, a in enumerate(people) for b in people[i + 1:])
    assert worst > 0.025 * 0.8  # tolerate brief small residual overlap


def cfg_with(starts):
    people = [PersonConfig(f"P{i}", s, 3, 3, (i, 0, 0)) for i, s in enumerate(starts)]
    return Config(SimConfig(), people)


def test_spawn_rerandomises_overlaps_and_bar():
    cfg = cfg_with([(0.5, 0.5), (0.5, 0.5), (0.5, 0.5), (0.5, 0.0)])
    sim = Simulation(cfg, seed=3)
    ps = sim.people
    assert (ps[0].x, ps[0].y) == pytest.approx(sim.world.from_fraction(0.5, 0.5))
    for i, a in enumerate(ps):
        assert sim.world.bar_contact(a.pos, a.radius) is None
        for b in ps[i + 1:]:
            assert math.hypot(a.x - b.x, a.y - b.y) >= 0.025 - 1e-9


def test_spawn_50_people_all_same_spot():
    sim = Simulation(cfg_with([(0.5, 0.5)] * 50), seed=1)
    assert len(sim.people) == 50


def test_simulation_steps_time():
    sim = Simulation(cfg_with([(0.5, 0.5)]), seed=1)
    sim.step(DT)
    assert sim.time == pytest.approx(DT)
