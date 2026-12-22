"""Load and validate the TOML config into dataclasses."""

from __future__ import annotations

import colorsys
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

MAX_PEOPLE = 50
LIKE_RANGE = (-5, 5)
LEVEL_RANGE = (1, 5)
GENDERS = ("", "female", "male")
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class ConfigError(ValueError):
    """Raised with all validation problems found in a config."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("Invalid config:\n  - " + "\n  - ".join(errors))


@dataclass(frozen=True)
class SimConfig:
    turn_seconds: float = 1.0
    drink_seconds: float = 10.0
    toilet_seconds: float = 15.0
    person_diameter: float = 0.025  # fraction of room width
    duration_seconds: float = 0.0  # 0 = run until Esc (headless needs --duration or this)


@dataclass(frozen=True)
class PersonConfig:
    name: str
    start: tuple[float, float]
    bar: int
    toilet: int
    color: tuple[int, int, int]
    likes: dict[str, int] = field(default_factory=dict)  # missing = 0
    gender: str = ""  # "female", "male" or "" (unstated); only used to pick pronouns in reports


@dataclass(frozen=True)
class Config:
    sim: SimConfig
    people: list[PersonConfig]


def auto_color(index: int) -> tuple[int, int, int]:
    """Well-spread distinct colour using golden-ratio hue steps."""
    hue = (index * 0.61803398875) % 1.0
    sat = 0.75 if index % 2 == 0 else 0.55
    val = 0.95 if index % 3 else 0.8
    r, g, b = colorsys.hsv_to_rgb(hue, sat, val)
    return round(r * 255), round(g * 255), round(b * 255)


def _is_num(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _parse_sim(raw: object, errors: list[str]) -> SimConfig:
    if not isinstance(raw, dict):
        errors.append("[sim] must be a table")
        return SimConfig()
    defaults = SimConfig()
    known = set(defaults.__dataclass_fields__)
    for key in raw:
        if key not in known:
            errors.append(f"[sim] unknown key '{key}'")
    values = {}
    for key in known:
        if key in raw:
            v = raw[key]
            if not _is_num(v) or v <= 0:
                errors.append(f"[sim] {key} must be a positive number")
            else:
                values[key] = float(v)
    if values.get("person_diameter", 0.0) > 0.2:
        errors.append("[sim] person_diameter must be at most 0.2")
    return SimConfig(**values)


def _parse_color(value: object, label: str, errors: list[str]) -> tuple[int, int, int] | None:
    if not isinstance(value, str) or not _HEX.match(value):
        errors.append(f"{label}: color must be a string like \"#e6194b\"")
        return None
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def parse_config(data: dict) -> Config:
    """Validate a parsed TOML dict. Raises ConfigError listing every problem."""
    errors: list[str] = []
    sim = _parse_sim(data.get("sim", {}), errors)

    raw_people = data.get("person", [])
    if not isinstance(raw_people, list):
        raise ConfigError(["'person' must be an array of tables ([[person]])"])
    if not raw_people:
        errors.append("at least one [[person]] is required")
    if len(raw_people) > MAX_PEOPLE:
        errors.append(f"at most {MAX_PEOPLE} people allowed (found {len(raw_people)})")

    # First pass: names
    names: list[str] = []
    for i, p in enumerate(raw_people):
        name = p.get("name") if isinstance(p, dict) else None
        if not isinstance(name, str) or not name.strip():
            errors.append(f"person #{i + 1}: name is required")
        elif name in names:
            errors.append(f"person #{i + 1}: duplicate name '{name}'")
        else:
            names.append(name)
    known = set(names)

    people: list[PersonConfig] = []
    explicit_colors: dict[tuple[int, int, int], str] = {}
    pending_color: list[int] = []  # indexes into people needing auto colour
    for i, p in enumerate(raw_people):
        if not isinstance(p, dict) or not isinstance(p.get("name"), str):
            continue
        name = p["name"]
        label = f"person '{name}'"
        for key in p:
            if key not in {"name", "start", "bar", "toilet", "color", "likes", "gender"}:
                errors.append(f"{label}: unknown key '{key}'")

        start = p.get("start")
        if (
            not isinstance(start, list)
            or len(start) != 2
            or not all(_is_num(c) and 0 <= c <= 1 for c in start)
        ):
            errors.append(f"{label}: start must be [x, y] with each value in 0..1")
            start = (0.5, 0.5)

        levels = []
        for key in ("bar", "toilet"):
            v = p.get(key)
            if isinstance(v, bool) or not isinstance(v, int) or not LEVEL_RANGE[0] <= v <= LEVEL_RANGE[1]:
                errors.append(f"{label}: {key} must be an integer 1..5")
                v = 3
            levels.append(v)

        likes: dict[str, int] = {}
        raw_likes = p.get("likes", {})
        if not isinstance(raw_likes, dict):
            errors.append(f"{label}: likes must be a table")
            raw_likes = {}
        for other, v in raw_likes.items():
            if other not in known:
                errors.append(f"{label}: likes unknown person '{other}'")
            elif other == name:
                errors.append(f"{label}: cannot have an opinion of themself")
            elif isinstance(v, bool) or not isinstance(v, int) or not LIKE_RANGE[0] <= v <= LIKE_RANGE[1]:
                errors.append(f"{label}: like for '{other}' must be an integer -5..5")
            else:
                likes[other] = v

        gender = p.get("gender", "")
        if gender not in GENDERS:
            errors.append(f"{label}: gender must be 'female' or 'male' (or left out)")
            gender = ""

        color = (0, 0, 0)
        if "color" in p:
            c = _parse_color(p["color"], label, errors)
            if c is not None:
                if c in explicit_colors:
                    errors.append(f"{label}: color duplicates that of '{explicit_colors[c]}'")
                else:
                    explicit_colors[c] = name
                color = c
        else:
            pending_color.append(len(people))

        people.append(PersonConfig(name, (float(start[0]), float(start[1])), levels[0], levels[1], color, likes, gender))

    # Assign automatic colours, skipping any that collide with explicit ones.
    used = set(explicit_colors)
    n = 0
    for idx in pending_color:
        while (c := auto_color(n)) in used:
            n += 1
        n += 1
        used.add(c)
        people[idx] = PersonConfig(**{**people[idx].__dict__, "color": c})

    if errors:
        raise ConfigError(errors)
    return Config(sim, people)


def load_config(path: str | Path) -> Config:
    path = Path(path)
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError([f"{path}: invalid TOML: {e}"]) from e
    return parse_config(data)
