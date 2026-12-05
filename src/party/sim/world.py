"""Room geometry. Units: room width = 1.0; height = 1 / aspect. y grows downward."""

from __future__ import annotations

import math
from dataclasses import dataclass

Vec = tuple[float, float]


@dataclass(frozen=True)
class Surface:
    """A nearby obstacle surface: distance from a circle's edge and outward normal."""

    distance: float
    normal: Vec


@dataclass(frozen=True)
class Contact:
    """Circle overlapping an obstacle. normal points from obstacle toward the circle."""

    normal: Vec
    penetration: float


class World:
    def __init__(self, person_diameter: float = 0.025, aspect: float = 16 / 9):
        self.diameter = person_diameter
        self.aspect = aspect
        self.width = 1.0
        self.height = 1.0 / aspect
        # Bar: top wall, centred, 50% of width, one person deep.
        self.bar = (0.25 * self.width, 0.0, 0.75 * self.width, person_diameter)
        # Toilet gap: left wall near the bottom, 3 diameters tall.
        gap = 3 * person_diameter
        self.gap_y1 = self.height - 2 * person_diameter
        self.gap_y0 = self.gap_y1 - gap
        self.gap_mid = (self.gap_y0 + self.gap_y1) / 2

    # --- toilet helpers -------------------------------------------------
    def in_gap(self, y: float) -> bool:
        return self.gap_y0 <= y <= self.gap_y1

    def in_exit_half(self, y: float) -> bool:
        return self.gap_y0 <= y < self.gap_mid

    def in_entry_half(self, y: float) -> bool:
        return self.gap_mid <= y <= self.gap_y1

    # --- conversions ----------------------------------------------------
    def from_fraction(self, fx: float, fy: float) -> Vec:
        return fx * self.width, fy * self.height

    # --- collisions -----------------------------------------------------
    def contacts(self, pos: Vec, r: float) -> list[Contact]:
        x, y = pos
        out: list[Contact] = []
        if x < r and not self.in_gap(y):
            out.append(Contact((1.0, 0.0), r - x))
        if x > self.width - r:
            out.append(Contact((-1.0, 0.0), r - (self.width - x)))
        if y < r:
            out.append(Contact((0.0, 1.0), r - y))
        if y > self.height - r:
            out.append(Contact((0.0, -1.0), r - (self.height - y)))
        c = self.bar_contact(pos, r)
        if c:
            out.append(c)
        return out

    def _bar_closest(self, pos: Vec) -> Vec:
        x0, y0, x1, y1 = self.bar
        return min(max(pos[0], x0), x1), min(max(pos[1], y0), y1)

    def bar_gap(self, pos: Vec, r: float) -> float:
        """Distance from the circle's edge to the bar (negative = overlapping)."""
        cx, cy = self._bar_closest(pos)
        return math.hypot(pos[0] - cx, pos[1] - cy) - r

    def bar_contact(self, pos: Vec, r: float) -> Contact | None:
        cx, cy = self._bar_closest(pos)
        dx, dy = pos[0] - cx, pos[1] - cy
        d = math.hypot(dx, dy)
        if d >= r:
            return None
        if d < 1e-9:  # centre inside the bar: push straight down
            return Contact((0.0, 1.0), r + (self.bar[3] - pos[1]))
        return Contact((dx / d, dy / d), r - d)

    def touching_bar(self, pos: Vec, r: float, tolerance: float) -> bool:
        return self.bar_gap(pos, r) <= tolerance

    def surfaces(self, pos: Vec, r: float) -> list[Surface]:
        """Nearby obstacle surfaces (for approach slowdown)."""
        x, y = pos
        out = []
        if not self.in_gap(y):
            out.append(Surface(x - r, (1.0, 0.0)))
        out.append(Surface(self.width - x - r, (-1.0, 0.0)))
        out.append(Surface(y - r, (0.0, 1.0)))
        out.append(Surface(self.height - y - r, (0.0, -1.0)))
        cx, cy = self._bar_closest(pos)
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy)
        if d > 1e-9:
            out.append(Surface(d - r, (dx / d, dy / d)))
        return out
