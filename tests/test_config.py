from pathlib import Path

import pytest

from party.config import MAX_PEOPLE, ConfigError, load_config, parse_config

ROOT = Path(__file__).parent.parent


def person(name, **kw):
    d = {"name": name, "start": [0.5, 0.5], "bar": 3, "toilet": 3}
    d.update(kw)
    return d


def errors_of(data):
    with pytest.raises(ConfigError) as e:
        parse_config(data)
    return "\n".join(e.value.errors)


def test_sample_config_loads():
    cfg = load_config(ROOT / "sample_config.toml")
    assert len(cfg.people) == 10
    assert cfg.sim.turn_seconds == 1.0
    colors = [p.color for p in cfg.people]
    assert len(set(colors)) == len(colors)
    alice = cfg.people[0]
    assert alice.color == (0xE6, 0x19, 0x4B)
    assert alice.likes["Bob"] == 3 and alice.likes["Jessica"] == 2 and alice.likes["Carl"] == -1


def test_unknown_like_name_detected():
    assert "unknown person 'Frank'" in errors_of(
        {"person": [person("Alice", likes={"Frank": 2})]}
    )


def test_defaults_and_missing_like_is_zero():
    cfg = parse_config({"person": [person("A"), person("B", likes={"A": -5})]})
    assert cfg.sim.drink_seconds == 10.0
    assert cfg.people[0].likes == {}
    assert cfg.people[1].likes == {"A": -5}


def test_auto_colours_unique_and_skip_explicit():
    people = [person(f"P{i}") for i in range(MAX_PEOPLE)]
    cfg = parse_config({"person": people})
    assert len({p.color for p in cfg.people}) == MAX_PEOPLE


def test_too_many_people():
    people = [person(f"P{i}") for i in range(MAX_PEOPLE + 1)]
    assert "at most 50" in errors_of({"person": people})


def test_no_people():
    assert "at least one" in errors_of({})


def test_duplicate_names():
    assert "duplicate name" in errors_of({"person": [person("A"), person("A")]})


@pytest.mark.parametrize("start", [[1.1, 0.5], [0.5], [-0.1, 0], "x", [True, 0.5]])
def test_bad_start(start):
    assert "start must be" in errors_of({"person": [person("A", start=start)]})


@pytest.mark.parametrize("key", ["bar", "toilet"])
@pytest.mark.parametrize("val", [0, 6, 2.5, "3", True])
def test_bad_levels(key, val):
    assert f"{key} must be an integer 1..5" in errors_of({"person": [person("A", **{key: val})]})


@pytest.mark.parametrize("val", [-6, 6, 1.5, "2"])
def test_bad_like_value(val):
    msg = errors_of({"person": [person("A"), person("B", likes={"A": val})]})
    assert "must be an integer -5..5" in msg


def test_self_like_rejected():
    assert "themself" in errors_of({"person": [person("A", likes={"A": 1})]})


def test_colour_validation():
    assert "color must be" in errors_of({"person": [person("A", color="red")]})
    msg = errors_of({"person": [person("A", color="#ffffff"), person("B", color="#FFFFFF")]})
    assert "duplicates" in msg


def test_unknown_keys_and_sim_values():
    assert "unknown key 'foo'" in errors_of({"person": [person("A", foo=1)]})
    msg = errors_of({"sim": {"turn_seconds": 0, "bogus": 1}, "person": [person("A")]})
    assert "turn_seconds must be a positive number" in msg and "unknown key 'bogus'" in msg


def test_all_errors_reported_together():
    msg = errors_of({"person": [person("A", bar=9, toilet=0)]})
    assert "bar" in msg and "toilet" in msg


def test_invalid_toml(tmp_path):
    f = tmp_path / "bad.toml"
    f.write_text("[[person\n")
    with pytest.raises(ConfigError, match="invalid TOML"):
        load_config(f)
