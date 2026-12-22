"""Event log: a Recorder observes a Simulation and writes one JSON event per line.

Line 1 is a header (config, seed, start time, world size). Every other line has "t" (sim seconds)
and "e" (event kind). People are always named, never numbered, so the log reads on its own.
"""

from __future__ import annotations

import dataclasses
import json
import math
from datetime import datetime
from typing import IO

from party.sim.person import Mode

CHAT_NEAR = 3.0  # diameters (centre to centre): "close enough to chat"
CHAT_FAR = 4.5  # diameters: beyond this a chat is breaking up (hysteresis)
CHAT_MIN_START = 3.0  # seconds spent near before a chat is logged
CHAT_MIN_END = 1.0  # seconds spent apart before a chat is over
BAR_LEAVE_DELAY = 1.5  # seconds clear of the bar before a bar visit is over
SNAPSHOT_EVERY = 2.0
COLLISION_COOLDOWN = 5.0  # per pair, so a bounce-and-bounce-again is one event
MODE_CODE = {Mode.IN_ROOM: "room", Mode.DRINKING: "bar", Mode.IN_TOILET: "toilet"}


class Recorder:
    def __init__(self, stream: IO[str], started: datetime | None = None):
        self.out = stream
        self.started = started or datetime.now()
        self._at_bar: dict[str, bool] = {}
        self._off_bar_since: dict[str, float] = {}
        self._drinks: dict[str, int] = {}
        self._mode: dict[str, Mode] = {}
        self._intent: dict[str, tuple] = {}
        self._near_since: dict[tuple[str, str], float] = {}
        self._far_since: dict[tuple[str, str], float] = {}
        self._chatting: set[tuple[str, str]] = set()
        self._last_hit: dict[tuple[str, str], float] = {}
        self._next_snapshot = 0.0
        self._t = 0.0
        self.ended = False

    # --- plumbing -----------------------------------------------------------
    def _write(self, obj: dict) -> None:
        self.out.write(json.dumps(obj, separators=(",", ":")) + "\n")

    def _emit(self, e: str, **data) -> None:
        self._write({"t": round(self._t, 2), "e": e, **data})

    # --- Simulation hooks ---------------------------------------------------
    def start(self, sim) -> None:
        w = sim.world
        self._write({
            "e": "header", "app": "party", "version": 1,
            "started": self.started.isoformat(timespec="seconds"),
            "seed": sim.seed,
            "world": {"width": w.width, "height": w.height, "diameter": w.diameter,
                      "bar": list(w.bar)},
            "config": dataclasses.asdict(sim.cfg),
        })
        self._emit("start", people=[
            {"name": p.name, "x": round(p.x, 4), "y": round(p.y, 4), "bar": p.bar_level,
             "toilet": p.toilet_level, "gender": p.gender, "thirst": round(p.thirst, 3), "wee": round(p.wee, 3),
             "likes": dict(p.likes)}
            for p in sim.people
        ])
        for p in sim.people:
            self._at_bar[p.name] = False
            self._drinks[p.name] = 0
            self._mode[p.name] = p.mode
            self._intent[p.name] = ("wander", None)

    def collision(self, a, b) -> None:
        key = tuple(sorted((a.name, b.name)))
        if self._t - self._last_hit.get(key, -1e9) < COLLISION_COOLDOWN:
            return
        self._last_hit[key] = self._t
        self._emit("collision", a=a.name, b=b.name)

    def after_step(self, sim) -> None:
        self._t = sim.time
        d = sim.world.diameter
        for p in sim.people:
            self._track_person(sim, p)
        self._track_chats(sim, d)
        if self._t >= self._next_snapshot:
            self._next_snapshot += SNAPSHOT_EVERY
            self._emit("snapshot", p={
                p.name: [round(p.x, 3), round(p.y, 3), MODE_CODE[p.mode],
                         round(p.thirst, 2), round(p.wee, 2)]
                for p in sim.people
            })

    def end(self, sim) -> None:
        if self.ended:
            return
        self.ended = True
        self._t = sim.time
        for pair in sorted(self._chatting):  # close chats still going
            self._emit("chat_end", a=pair[0], b=pair[1], still_going=True)
        self._emit("end", duration=round(sim.time, 2), people={
            p.name: {"thirst": round(p.thirst, 3), "wee": round(p.wee, 3), "x": round(p.x, 4),
                     "y": round(p.y, 4), "mode": MODE_CODE[p.mode]}
            for p in sim.people
        })
        self.out.flush()

    # --- per-person events --------------------------------------------------
    def _track_person(self, sim, p) -> None:
        name = p.name
        w = sim.world
        mode = p.mode
        prev_mode = self._mode[name]
        if mode is Mode.IN_TOILET and prev_mode is not Mode.IN_TOILET:
            self._emit("toilet_exit", who=name, wee=round(p.wee, 2))
            self._at_bar[name] = False  # leaving the room ends any bar visit silently
        elif prev_mode is Mode.IN_TOILET and mode is not Mode.IN_TOILET:
            self._emit("toilet_return", who=name)
            self._drinks[name] = 0
        self._mode[name] = mode
        if mode is Mode.IN_TOILET:
            return

        touching = w.touching_bar(p.pos, p.radius, sim.brain.bar_tolerance * 2 * p.radius)
        if touching:
            self._off_bar_since.pop(name, None)
        elif self._at_bar[name]:  # only leave once clear of the bar for a moment (no flicker)
            if self._t - self._off_bar_since.setdefault(name, self._t) < BAR_LEAVE_DELAY:
                touching = True
            else:
                self._off_bar_since.pop(name, None)
        if touching != self._at_bar[name]:
            self._at_bar[name] = touching
            x0, _, x1, _ = w.bar
            along = round(min(1.0, max(0.0, (p.x - x0) / (x1 - x0))) * 100)
            if touching:
                self._emit("bar_arrive", who=name, along=along, thirst=round(p.thirst, 2),
                           beside=self._neighbours(sim, p, 2.5))
            else:
                self._emit("bar_leave", who=name, thirst=round(p.thirst, 2))
        if p.drinks > self._drinks[name]:
            self._emit("drink", who=name, n=p.drinks)
        self._drinks[name] = p.drinks

        if p.intent != self._intent[name]:
            self._intent[name] = p.intent
            why, target = p.intent
            if target is None:
                self._emit("intent", who=name, why=why)
            else:
                self._emit("intent", who=name, why=why, target=target)

    @staticmethod
    def _neighbours(sim, p, diameters: float) -> list[str]:
        lim = diameters * sim.world.diameter
        return sorted(o.name for o in sim.people
                      if o is not p and o.mode is not Mode.IN_TOILET
                      and math.hypot(o.x - p.x, o.y - p.y) <= lim)

    # --- chats (proximity with hysteresis) ----------------------------------
    def _track_chats(self, sim, d: float) -> None:
        here = [p for p in sim.people if p.mode is not Mode.IN_TOILET]
        t = self._t
        seen = set()
        for i, a in enumerate(here):
            for b in here[i + 1:]:
                key = tuple(sorted((a.name, b.name)))
                seen.add(key)
                dist = math.hypot(a.x - b.x, a.y - b.y) / d
                if key in self._chatting:
                    if dist > CHAT_FAR:
                        since = self._far_since.setdefault(key, t)
                        if t - since >= CHAT_MIN_END:
                            self._chatting.discard(key)
                            self._far_since.pop(key, None)
                            self._emit("chat_end", a=key[0], b=key[1])
                    else:
                        self._far_since.pop(key, None)
                elif dist <= CHAT_NEAR:
                    since = self._near_since.setdefault(key, t)
                    if t - since >= CHAT_MIN_START:
                        self._chatting.add(key)
                        self._near_since.pop(key, None)
                        la, lb = a.likes.get(b.name, 0), b.likes.get(a.name, 0)
                        self._emit("chat_start", a=a.name, b=b.name, like_ab=la, like_ba=lb,
                                   near_since=round(since, 2))
                else:
                    self._near_since.pop(key, None)
        # a chat partner who went to the toilet ends the chat at once
        for key in list(self._chatting):
            if key not in seen:
                self._chatting.discard(key)
                self._far_since.pop(key, None)
                self._emit("chat_end", a=key[0], b=key[1], left_room=True)
        for key in list(self._near_since):
            if key not in seen:
                del self._near_since[key]


def open_recorder(path, started: datetime | None = None) -> Recorder:
    """A Recorder writing to `path` (parent folders are created)."""
    from pathlib import Path

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = Recorder(open(path, "w", encoding="utf-8"), started)
    rec.path = path
    return rec


def close_recorder(rec: Recorder) -> None:
    rec.out.close()


def stamp(dt: datetime) -> str:
    return dt.strftime("%Y%m%d-%H%M%S")
