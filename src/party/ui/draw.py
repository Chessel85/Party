"""Rendering of the room and people with pygame."""

from __future__ import annotations

import math

import pygame

from party.sim.person import Mode, Person
from party.sim.sim import Simulation

BG = (24, 26, 33)
FLOOR = (38, 41, 52)
WALL = (190, 190, 200)
BAR = (150, 98, 55)
BAR_EDGE = (205, 150, 95)
TOILET_MARK = (90, 140, 200)
WALL_PX = 4


class Renderer:
    def __init__(self, surface: pygame.Surface, sim: Simulation):
        self.surface = surface
        self.sim = sim
        self.scale = surface.get_width() / sim.world.width  # px per world unit

    def _px(self, x: float, y: float) -> tuple[int, int]:
        return round(x * self.scale), round(y * self.scale)

    def draw(self) -> None:
        s, w = self.surface, self.sim.world
        s.fill(FLOOR)
        self._draw_bar()
        self._draw_walls()
        for p in self.sim.people:
            if p.mode is not Mode.IN_TOILET:
                self._draw_person(p)

    def _draw_bar(self) -> None:
        x0, y0, x1, y1 = self.sim.world.bar
        a, b = self._px(x0, y0), self._px(x1, y1)
        rect = pygame.Rect(a[0], a[1], b[0] - a[0], b[1] - a[1])
        pygame.draw.rect(self.surface, BAR, rect)
        pygame.draw.line(self.surface, BAR_EDGE, rect.bottomleft, rect.bottomright, 2)

    def _draw_walls(self) -> None:
        s, w = self.surface, self.sim.world
        W, H = s.get_width(), s.get_height()
        t = WALL_PX
        # Left wall is drawn in two pieces, leaving the toilet gap open.
        g0, g1 = round(w.gap_y0 * self.scale), round(w.gap_y1 * self.scale)
        gm = (g0 + g1) // 2
        pygame.draw.rect(s, WALL, (0, 0, W, t))
        pygame.draw.rect(s, WALL, (0, H - t, W, t))
        pygame.draw.rect(s, WALL, (W - t, 0, t, H))
        pygame.draw.rect(s, WALL, (0, 0, t, g0))
        pygame.draw.rect(s, WALL, (0, g1, t, H - g1))
        # Subtle marker for the toilet: outline of the gap, with an arrow on the exit half.
        pygame.draw.line(s, TOILET_MARK, (t, g0), (t, g1), 2)
        pygame.draw.line(s, TOILET_MARK, (0, gm), (t + 6, gm), 1)

    def _draw_person(self, p: Person) -> None:
        s = self.surface
        cx, cy = self._px(p.x, p.y)
        r = max(2, round(p.radius * self.scale))
        pygame.draw.circle(s, p.color, (cx, cy), r)
        pygame.draw.circle(s, (15, 15, 20), (cx, cy), r, 1)
        # Two eyes, offset to either side of the heading direction.
        hx, hy = math.cos(p.heading), math.sin(p.heading)
        px, py = -hy, hx
        eye_r = max(1, round(r * 0.22))
        pupil_r = max(1, round(eye_r * 0.5))
        for side in (-1, 1):
            ex = cx + (hx * 0.35 + px * 0.38 * side) * r
            ey = cy + (hy * 0.35 + py * 0.38 * side) * r
            pygame.draw.circle(s, (255, 255, 255), (round(ex), round(ey)), eye_r)
            pygame.draw.circle(
                s, (0, 0, 0), (round(ex + hx * eye_r * 0.5), round(ey + hy * eye_r * 0.5)), pupil_r
            )
