"""Top-level simulation object."""

from __future__ import annotations

import random

from party.config import Config
from party.sim import brain, physics
from party.sim.brain import BrainParams
from party.sim.person import Mode, Person
from party.sim.physics import PhysicsParams
from party.sim.spawn import spawn_people
from party.sim.world import World


class Simulation:
    def __init__(self, cfg: Config, seed: int | None = None, aspect: float = 16 / 9,
                 params: PhysicsParams | None = None, brain_params: BrainParams | None = None, log=None):
        self.cfg = cfg
        self.seed = seed
        self.log = log  # optional Recorder (party.report.events); the sim never needs it
        self.rng = random.Random(seed)
        self.world = World(cfg.sim.person_diameter, aspect)
        self.params = params or PhysicsParams()
        self.brain = brain_params or BrainParams()
        self.people: list[Person] = spawn_people(cfg, self.world, self.rng)
        for p in self.people:
            rate = self.brain.need_rate_per_level
            p.thirst_rate = p.bar_level * rate
            p.base_wee_rate = p.toilet_level * rate
            p.wee_rate = p.base_wee_rate
            p.thirst = (p.bar_level - 1) / 4  # heavy drinkers start thirsty
            p.turn_timer = self.rng.uniform(0, cfg.sim.turn_seconds)  # stagger decisions
        self.time = 0.0
        if self.log:
            self.log.start(self)

    def finish(self) -> None:
        """Tell the log the run is over."""
        if self.log:
            self.log.end(self)

    def step(self, dt: float) -> None:
        for p in self.people:
            if p.mode is Mode.IN_TOILET:
                self._toilet_tick(p, dt)
            else:
                self._needs_tick(p, dt)
        hit = self.log.collision if self.log else None
        physics.step(self.people, self.world, self.params, dt, hit)
        for p in self.people:
            if p.mode is Mode.IN_ROOM:
                self._drink_tick(p, dt)
                if p.x <= 0.0:  # centre has crossed the wall through the gap
                    self._enter_toilet(p)
        self.time += dt
        if self.log:
            self.log.after_step(self)

    # --- per-person pieces ------------------------------------------------
    def _needs_tick(self, p: Person, dt: float) -> None:
        p.thirst = min(1.0, p.thirst + p.thirst_rate * dt)
        p.wee = min(1.0, p.wee + p.wee_rate * dt)
        p.turn_timer -= dt
        if p.turn_timer <= 0:
            p.turn_timer += self.cfg.sim.turn_seconds
            p.intent = brain.decide(p, self.people, self.world, self.params, self.brain, self.rng)

    def _drink_tick(self, p: Person, dt: float) -> None:
        touching = self.world.touching_bar(p.pos, p.radius, self.brain.bar_tolerance * 2 * p.radius)
        if not touching or p.thirst < self.brain.drink_threshold:
            return  # progress is paused, not lost
        p.drink_time += dt
        if p.drink_time >= self.cfg.sim.drink_seconds:
            p.drink_time = 0.0
            p.thirst = 0.0
            p.drinks += 1
            p.wee_rate = p.base_wee_rate * (1 + self.brain.drink_wee_bonus * p.drinks)

    def _enter_toilet(self, p: Person) -> None:
        p.mode = Mode.IN_TOILET
        p.toilet_time = self.cfg.sim.toilet_seconds
        p.speed = 0.0
        p.drink_time = 0.0

    def _toilet_tick(self, p: Person, dt: float) -> None:
        p.toilet_time -= dt
        if p.toilet_time > 0:
            return
        # Reappear on the wall in the entry half, walking left -> right.
        w = self.world
        p.mode = Mode.IN_ROOM
        p.x, p.y = 0.0, (w.gap_mid + w.gap_y1) / 2
        p.heading = p.desired_heading = 0.0
        p.speed = p.desired_speed = self.params.max_speed * self.brain.walk_speed_frac
        p.wee = 0.0
        p.drinks = 0
        p.wee_rate = p.base_wee_rate
        p.toilet_time = 0.0
        p.turn_timer = self.cfg.sim.turn_seconds  # keep walking in for a turn
