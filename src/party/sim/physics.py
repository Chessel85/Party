"""Per-frame kinematics and collision resolution."""

from __future__ import annotations

import math
from dataclasses import dataclass

from party.sim.person import Mode, Person
from party.sim.world import World


@dataclass(frozen=True)
class PhysicsParams:
    max_speed: float = 0.12  # room widths / s
    accel: float = 0.4  # speed gain, room widths / s^2
    brake: float = 0.8  # speed loss
    turn_rate: float = math.radians(120)  # rad / s
    restitution: float = 0.5
    slow_distance: float = 3.0  # in diameters: start slowing toward obstacles
    min_approach_frac: float = 0.25  # approach never slows below this fraction of max
    crowd_radius: float = 3.0  # in diameters
    crowd_factor: float = 0.15  # speed cap = max / (1 + factor * neighbours)
    iterations: int = 3


def wrap_angle(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


def speed_cap(p: Person, others: list[Person], world: World, prm: PhysicsParams) -> float:
    """Max speed allowed by crowding and by approaching walls/bar."""
    d = 2 * p.radius
    crowd = sum(
        1
        for o in others
        if o is not p
        and o.mode is Mode.IN_ROOM
        and math.hypot(o.x - p.x, o.y - p.y) < prm.crowd_radius * d
    )
    cap = prm.max_speed / (1 + prm.crowd_factor * crowd)
    vx, vy = p.vel
    for s in world.surfaces(p.pos, p.radius):
        if vx * s.normal[0] + vy * s.normal[1] < 0:  # moving toward it
            frac = s.distance / (prm.slow_distance * d)
            cap = min(cap, prm.max_speed * min(1.0, max(prm.min_approach_frac, frac)))
    return cap


def move(p: Person, cap: float, world: World, prm: PhysicsParams, dt: float) -> None:
    """Steer toward the desired heading, change speed toward the desired speed, integrate."""
    diff = wrap_angle(p.desired_heading - p.heading)
    step = prm.turn_rate * dt
    p.heading = wrap_angle(p.heading + max(-step, min(step, diff)))
    target = min(max(0.0, p.desired_speed), cap)
    if p.speed < target:
        p.speed = min(target, p.speed + prm.accel * dt)
    else:
        p.speed = max(target, p.speed - prm.brake * dt)
    p.x += p.speed * math.cos(p.heading) * dt
    p.y += p.speed * math.sin(p.heading) * dt


def _bounce(p: Person, normal: tuple[float, float], e: float) -> None:
    vx, vy = p.vel
    vn = vx * normal[0] + vy * normal[1]
    if vn < 0:
        p.set_vel(vx - (1 + e) * vn * normal[0], vy - (1 + e) * vn * normal[1])


def resolve_collisions(people: list[Person], world: World, prm: PhysicsParams, on_collision=None) -> None:
    e = prm.restitution
    active = [p for p in people if p.mode is Mode.IN_ROOM]
    for _ in range(prm.iterations):
        for i, a in enumerate(active):
            for b in active[i + 1 :]:
                dx, dy = b.x - a.x, b.y - a.y
                dist = math.hypot(dx, dy)
                min_d = a.radius + b.radius
                if dist >= min_d:
                    continue
                if dist < 1e-9:  # coincident: separate along an arbitrary axis
                    nx, ny, dist = 1.0, 0.0, 0.0
                else:
                    nx, ny = dx / dist, dy / dist
                push = (min_d - dist) / 2
                a.x -= nx * push
                a.y -= ny * push
                b.x += nx * push
                b.y += ny * push
                avx, avy = a.vel
                bvx, bvy = b.vel
                vn = (bvx - avx) * nx + (bvy - avy) * ny
                if vn < 0:  # approaching; equal masses
                    if on_collision is not None:
                        on_collision(a, b)
                    j = -(1 + e) * vn / 2
                    a.set_vel(avx - j * nx, avy - j * ny)
                    b.set_vel(bvx + j * nx, bvy + j * ny)
        for p in active:
            for c in world.contacts(p.pos, p.radius):
                p.x += c.normal[0] * c.penetration
                p.y += c.normal[1] * c.penetration
                _bounce(p, c.normal, e)


def step(people: list[Person], world: World, prm: PhysicsParams, dt: float, on_collision=None) -> None:
    active = [p for p in people if p.mode is Mode.IN_ROOM]
    caps = [speed_cap(p, active, world, prm) for p in active]
    for p, cap in zip(active, caps):
        move(p, cap, world, prm, dt)
    resolve_collisions(people, world, prm, on_collision)
