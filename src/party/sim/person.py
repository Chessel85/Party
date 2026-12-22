"""Per-person simulation state."""

from __future__ import annotations

import enum
import math
from dataclasses import dataclass, field


class Mode(enum.Enum):
    IN_ROOM = "in_room"
    DRINKING = "drinking"
    IN_TOILET = "in_toilet"


@dataclass
class Person:
    name: str
    x: float
    y: float
    radius: float
    color: tuple[int, int, int] = (255, 255, 255)
    heading: float = 0.0  # radians, 0 = +x (right), pi/2 = +y (down)
    speed: float = 0.0
    desired_heading: float = 0.0
    desired_speed: float = 0.0
    mode: Mode = Mode.IN_ROOM
    bar_level: int = 3
    toilet_level: int = 3
    gender: str = ""
    likes: dict[str, int] = field(default_factory=dict)
    thirst: float = 0.0
    wee: float = 0.0
    wee_rate: float = 0.0
    thirst_rate: float = 0.0  # per second
    base_wee_rate: float = 0.0  # per second, before drinks
    drinks: int = 0  # drinks since the last toilet visit
    drink_time: float = 0.0
    toilet_time: float = 0.0  # seconds left in the toilet
    turn_timer: float = 0.0  # seconds until the next brain decision
    intent: tuple[str, str | None] = ("wander", None)  # why the last decision went as it did

    @property
    def pos(self) -> tuple[float, float]:
        return self.x, self.y

    @property
    def vel(self) -> tuple[float, float]:
        return self.speed * math.cos(self.heading), self.speed * math.sin(self.heading)

    def set_vel(self, vx: float, vy: float) -> None:
        s = math.hypot(vx, vy)
        self.speed = s
        if s > 1e-9:
            self.heading = math.atan2(vy, vx)
