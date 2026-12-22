import io
import json
from datetime import datetime

import pytest

from party.__main__ import main
from party.config import load_config
from party.report import render
from party.report.build import build_report
from party.report.episodes import load_log
from party.report.events import Recorder
from party.sim.sim import Simulation

DT = 1 / 30


@pytest.fixture(scope="module")
def log_text():
    buf = io.StringIO()
    sim = Simulation(load_config("sample_config.toml"), seed=1,
                     log=Recorder(buf, datetime(2026, 1, 2, 3, 4, 5)))
    for _ in range(int(90 / DT)):
        sim.step(DT)
    sim.finish()
    return buf.getvalue()


@pytest.fixture
def log_file(tmp_path, log_text):
    p = tmp_path / "party-test.jsonl"
    p.write_text(log_text, encoding="utf-8")
    return p


def test_log_is_json_lines_with_header_and_end(log_text):
    events = [json.loads(line) for line in log_text.splitlines()]
    assert events[0]["e"] == "header" and events[0]["started"] == "2026-01-02T03:04:05"
    assert events[1]["e"] == "start" and events[-1]["e"] == "end"
    kinds = {e["e"] for e in events}
    assert {"snapshot", "intent", "bar_arrive", "chat_start"} <= kinds
    assert all("who" not in e or isinstance(e["who"], str) for e in events)  # names, not indexes


def test_log_round_trip(log_file):
    log = load_log(log_file)
    assert log.duration == pytest.approx(90, abs=0.1)
    assert "Alice" in log.people and log.people["Alice"].bar == 5
    assert log.visits and log.chats


def test_sim_without_log_still_works():
    sim = Simulation(load_config("sample_config.toml"), seed=1)
    sim.step(DT)
    sim.finish()


def test_report_has_all_sections(log_file):
    md = build_report(load_log(log_file))
    assert "Friday 02 January 2026, 03:04:05" in md
    assert "**Duration:** 1 minute 30 seconds" in md
    assert "| Person | Drink need | Wee need | Most attracted to | Most repelled by |" in md
    assert "## Summary of the party" in md
    assert "### Alice" in md and "Started at " in md
    assert "| Carl | 4 " in md and "Diane (-5)" in md


def _scripted(events):
    header = {"e": "header", "started": "2026-01-01T00:00:00", "seed": 0,
              "world": {"width": 1.0, "height": 0.5, "diameter": 0.025, "bar": [0.25, 0, 0.75, 0.025]}}
    start = {"t": 0, "e": "start", "people": [
        {"name": n, "x": x, "y": 0.25, "bar": 3, "toilet": 3, "thirst": 0, "wee": 0, "likes": lk}
        for n, x, lk in (("Zara", 0.5, {"Paul": 5}), ("Paul", 0.52, {"Zara": 5}), ("Phil", 0.9, {}))]}
    end = {"t": 60, "e": "end", "duration": 60, "people": {
        n: {"thirst": 0.1, "wee": 0.2, "x": 0.5, "y": 0.25, "mode": "room"} for n in ("Zara", "Paul", "Phil")}}
    return "\n".join(json.dumps(e) for e in [header, start, *events, end]) + "\n"


def test_chat_ended_by_third_person_and_leaver(tmp_path):
    snap = {"t": 30, "e": "snapshot", "p": {"Zara": [0.5, 0.25, "room", 0, 0],
            "Paul": [0.52, 0.25, "room", 0, 0], "Phil": [0.55, 0.25, "room", 0, 0]}}
    events = [
        {"t": 10, "e": "chat_start", "a": "Paul", "b": "Zara", "like_ab": 5, "like_ba": 5, "near_since": 6},
        snap,
        {"t": 31, "e": "intent", "who": "Zara", "why": "bar"},
        {"t": 32, "e": "chat_end", "a": "Paul", "b": "Zara"},
        {"t": 50, "e": "intent", "who": "Zara", "why": "wander"},
    ]
    p = tmp_path / "s.jsonl"
    p.write_text(_scripted(events))
    md = build_report(load_log(p))
    assert "Paul and Zara got chatting." in md
    assert "broke up when Phil came over, at which point Zara left for the bar" in md
    assert "My chat with Paul ended when Phil came over; I left for the bar." in md


def test_bump_context_and_short_chats_ignored(tmp_path):
    events = [
        {"t": 5, "e": "toilet_exit", "who": "Phil", "wee": 0.9},
        {"t": 20, "e": "toilet_return", "who": "Phil"},
        {"t": 21, "e": "collision", "a": "Zara", "b": "Phil"},
        {"t": 30, "e": "chat_start", "a": "Paul", "b": "Zara", "like_ab": 5, "like_ba": 5, "near_since": 29},
        {"t": 31, "e": "chat_end", "a": "Paul", "b": "Zara"},
    ]
    p = tmp_path / "s.jsonl"
    p.write_text(_scripted(events))
    md = build_report(load_log(p))
    assert "I bumped into Phil as Phil came back in from the toilet." in md
    assert "got chatting" not in md  # too short to count


def test_pandoc_missing_still_writes_markdown(log_file, tmp_path, monkeypatch):
    monkeypatch.setattr(render, "find_pandoc", lambda: None)
    res = render.generate_report(log_file, tmp_path / "out")
    assert res.markdown.exists() and res.html is None
    assert "pandoc was not found" in res.messages[0]


def test_html_written_when_pandoc_present(log_file, tmp_path):
    if not render.find_pandoc():
        pytest.skip("pandoc not installed")
    res = render.generate_report(log_file, tmp_path / "out")
    html = res.html.read_text(encoding="utf-8")
    assert 'lang="en-GB"' in html and "<table" in html and "<title>Party report" in html


def test_headless_cli_writes_log_and_report(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(render, "find_pandoc", lambda: None)
    cfg = str(__import__("pathlib").Path(__file__).parent.parent / "sample_config.toml")
    code = main([cfg, "--headless", "--duration", "20", "--seed", "3"])
    out = capsys.readouterr().out
    assert code == 2  # report written but no HTML
    assert list((tmp_path / "logs").glob("party-*.jsonl")) and list((tmp_path / "reports").glob("*.md"))
    assert "Log: " in out and "Report (Markdown): " in out


def test_report_command_errors_are_plain_text(tmp_path, capsys):
    assert main(["report", str(tmp_path / "nope.jsonl")]) == 1
    assert "not found" in capsys.readouterr().err
    bad = tmp_path / "bad.jsonl"
    bad.write_text("hello\n")
    assert main(["report", str(bad)]) == 1
    assert "Could not write the report" in capsys.readouterr().err


def test_pronouns_follow_gender(log_file):
    log = load_log(log_file)
    assert log.them("Diane") == "her" and log.them("Carl") == "him"
    log.people["Carl"].gender = ""
    assert log.them("Carl") == "them"


def test_bad_gender_rejected():
    from party.config import ConfigError, parse_config

    with pytest.raises(ConfigError, match="gender"):
        parse_config({"person": [{"name": "A", "start": [0.5, 0.5], "bar": 3, "toilet": 3, "gender": "x"}]})


def test_duration_wording():
    from party.report.build import duration_text

    assert duration_text(90) == "1 minute 30 seconds"
    assert duration_text(45) == "45 seconds"
    assert duration_text(120) == "2 minutes"
    assert duration_text(61) == "1 minute 1 second"


def test_people_table_has_no_blanks_and_config_levels_only(log_file):
    md = build_report(load_log(log_file))
    rows = [r for r in md.splitlines() if r.startswith("| ") and "Person" not in r and "---" not in r]
    people_rows = rows[:10]
    assert len(people_rows) == 10
    for r in people_rows:
        cells = [c.strip() for c in r.strip("|").split("|")]
        assert all(c and c != "-" for c in cells), r
        assert "ended" not in r
    assert "Needs are the 1 to 5" not in md


def test_summary_is_a_timestamped_table(log_file):
    md = build_report(load_log(log_file))
    assert "| Time | What happened |" in md
    assert "(minutes:seconds" not in md


def test_sample_config_lists_everyone():
    cfg = load_config("sample_config.toml")
    names = {p.name for p in cfg.people}
    for p in cfg.people:
        assert set(p.likes) == names - {p.name}
