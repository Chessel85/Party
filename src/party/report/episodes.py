"""Read a log and derive episodes (bar visits, toilet trips, chats, intents, bumps)."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

REAL_VISIT_SECONDS = 5.0  # a bar visit shorter than this with no drink was just passing by
MIN_INTENT_SECONDS = 3.0  # shorter intentions are noise
MIN_CHAT_SECONDS = 5.0


def mmss(t: float) -> str:
    t = int(round(t))
    return f"{t // 60:02d}:{t % 60:02d}"


@dataclass
class BarVisit:
    who: str
    start: float
    end: float
    along: int  # percent along the bar from its left end
    beside: list[str]
    drinks: int = 0

    @property
    def real(self) -> bool:
        return self.drinks > 0 or self.end - self.start >= REAL_VISIT_SECONDS


@dataclass
class ToiletTrip:
    who: str
    start: float
    end: float | None  # None = still in there at the end


@dataclass
class Chat:
    a: str
    b: str
    start: float  # when they first got close
    end: float
    like_ab: int
    like_ba: int
    still_going: bool = False

    @property
    def friendly(self) -> bool:
        return self.like_ab >= 0 and self.like_ba >= 0

    def other(self, who: str) -> str:
        return self.b if who == self.a else self.a


@dataclass
class Intent:
    who: str
    start: float
    end: float
    why: str
    target: str | None


@dataclass
class Bump:
    t: float
    a: str
    b: str


@dataclass
class Person:
    name: str
    x: float
    y: float
    bar: int
    toilet: int
    thirst: float
    wee: float
    likes: dict[str, int]
    gender: str = ""
    final_thirst: float = 0.0
    final_wee: float = 0.0
    final_x: float = 0.0
    final_y: float = 0.0


@dataclass
class Log:
    header: dict
    people: dict[str, Person]
    duration: float
    visits: list[BarVisit] = field(default_factory=list)
    drinks: list[tuple[float, str, int]] = field(default_factory=list)
    trips: list[ToiletTrip] = field(default_factory=list)
    chats: list[Chat] = field(default_factory=list)
    intents: list[Intent] = field(default_factory=list)
    bumps: list[Bump] = field(default_factory=list)
    snapshots: list[tuple[float, dict]] = field(default_factory=list)

    @property
    def world(self) -> dict:
        return self.header["world"]

    def pct(self, x: float, y: float) -> tuple[int, int]:
        w = self.world
        return round(100 * x / w["width"]), round(100 * y / w["height"])

    def dist_diam(self, a: tuple[float, float], b: tuple[float, float]) -> float:
        return math.hypot(a[0] - b[0], a[1] - b[1]) / self.world["diameter"]

    def positions_at(self, t: float) -> dict[str, tuple[float, float]]:
        """People's positions from the snapshot nearest in time (people in the toilet omitted)."""
        if not self.snapshots:
            return {}
        _, snap = min(self.snapshots, key=lambda s: abs(s[0] - t))
        return {n: (v[0], v[1]) for n, v in snap.items() if v[2] != "toilet"}

    def them(self, who: str) -> str:
        """Object pronoun for a person: her / him / them when unstated."""
        return {"female": "her", "male": "him"}.get(self.people[who].gender, "them")

    def like(self, a: str, b: str) -> int:
        return self.people[a].likes.get(b, 0)

    def trip_exits_near(self, who: str, t: float, before: float, after: float) -> ToiletTrip | None:
        return next((tr for tr in self.trips
                     if tr.who == who and t - before <= tr.start <= t + after), None)

    def returns_near(self, who: str, t: float, before: float, after: float) -> ToiletTrip | None:
        return next((tr for tr in self.trips
                     if tr.who == who and tr.end is not None and t - before <= tr.end <= t + after),
                    None)


def read_events(path: str | Path) -> list[dict]:
    events = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}: line {n} is not valid JSON ({e.msg})") from None
    if not events or events[0].get("e") != "header":
        raise ValueError(f"{path}: not a party log (first line should be the header)")
    return events


def load_log(path: str | Path) -> Log:
    events = read_events(path)
    header = events[0]
    start = next((e for e in events if e["e"] == "start"), None)
    if start is None:
        raise ValueError(f"{path}: log has no start event")
    people = {
        p["name"]: Person(p["name"], p["x"], p["y"], p["bar"], p["toilet"], p["thirst"], p["wee"],
                          {k: int(v) for k, v in p["likes"].items()}, p.get("gender", ""))
        for p in start["people"]
    }
    end = next((e for e in reversed(events) if e["e"] == "end"), None)
    duration = end["duration"] if end else max(e.get("t", 0.0) for e in events)  # cut-off log
    log = Log(header, people, duration)
    if end:
        for n, s in end["people"].items():
            if n in people:
                p = people[n]
                p.final_thirst, p.final_wee, p.final_x, p.final_y = s["thirst"], s["wee"], s["x"], s["y"]

    open_visit: dict[str, BarVisit] = {}
    open_trip: dict[str, ToiletTrip] = {}
    open_chat: dict[tuple[str, str], Chat] = {}
    open_intent: dict[str, Intent] = {}
    for e in events[1:]:
        kind, t = e["e"], e.get("t", 0.0)
        if kind == "bar_arrive":
            v = BarVisit(e["who"], t, duration, e["along"], e.get("beside", []))
            open_visit[e["who"]] = v
            log.visits.append(v)
        elif kind == "bar_leave":
            if v := open_visit.pop(e["who"], None):
                v.end = t
        elif kind == "drink":
            log.drinks.append((t, e["who"], e["n"]))
            if v := open_visit.get(e["who"]):
                v.drinks += 1
        elif kind == "toilet_exit":
            if v := open_visit.pop(e["who"], None):
                v.end = t
            tr = ToiletTrip(e["who"], t, None)
            open_trip[e["who"]] = tr
            log.trips.append(tr)
        elif kind == "toilet_return":
            if tr := open_trip.pop(e["who"], None):
                tr.end = t
        elif kind == "chat_start":
            key = tuple(sorted((e["a"], e["b"])))
            open_chat[key] = Chat(e["a"], e["b"], e.get("near_since", t), duration,
                                  e["like_ab"], e["like_ba"])
            log.chats.append(open_chat[key])
        elif kind == "chat_end":
            if c := open_chat.pop(tuple(sorted((e["a"], e["b"]))), None):
                c.end, c.still_going = t, bool(e.get("still_going"))
        elif kind == "intent":
            who = e["who"]
            if prev := open_intent.get(who):
                prev.end = t
            it = Intent(who, t, duration, e["why"], e.get("target"))
            open_intent[who] = it
            log.intents.append(it)
        elif kind == "collision":
            log.bumps.append(Bump(t, e["a"], e["b"]))
        elif kind == "snapshot":
            log.snapshots.append((t, e["p"]))
    # An intent is only worth reporting if it lasted; wander is never reported.
    log.intents = [i for i in log.intents
                   if i.why != "wander" and i.end - i.start >= MIN_INTENT_SECONDS]
    log.chats = [c for c in log.chats if c.end - c.start >= MIN_CHAT_SECONDS]
    return log
