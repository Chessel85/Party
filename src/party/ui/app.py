"""pygame main loop: fullscreen, fixed 30 fps, Esc quits."""

from __future__ import annotations

import pygame

from party.config import Config
from party.sim.sim import Simulation
from party.ui.draw import Renderer

FPS = 30


def run(cfg: Config, seed: int | None = None, windowed: bool = False, max_frames: int | None = None,
        log=None, duration: float | None = None) -> None:
    pygame.init()
    try:
        if windowed:
            screen = pygame.display.set_mode((1280, 720))
        else:
            screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        pygame.display.set_caption("Party")
        pygame.mouse.set_visible(windowed)
        w, h = screen.get_size()
        sim = Simulation(cfg, seed=seed, aspect=w / h, log=log)
        renderer = Renderer(screen, sim)
        clock = pygame.time.Clock()
        frames = 0
        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT or (
                    event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
                ):
                    running = False
            sim.step(1.0 / FPS)
            renderer.draw()
            pygame.display.flip()
            clock.tick(FPS)
            frames += 1
            if max_frames is not None and frames >= max_frames:
                running = False
            if duration is not None and sim.time >= duration:
                running = False
        sim.finish()
    finally:
        pygame.quit()
