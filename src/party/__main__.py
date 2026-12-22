"""Entry point.

    uv run party [config.toml] [--windowed] [--headless] [--duration SECONDS] [--seed N] [--no-report]
    uv run party report <log.jsonl>
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from party.config import ConfigError, load_config

LOG_DIR = Path("logs")
REPORT_DIR = Path("reports")
HEADLESS_DEFAULT_SECONDS = 300.0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="party", description="A party simulation.")
    ap.add_argument("config", nargs="?", default="sample_config.toml", help="TOML config file")
    ap.add_argument("--windowed", action="store_true", help="1280x720 window instead of fullscreen")
    ap.add_argument("--headless", action="store_true", help="no display; run at full speed")
    ap.add_argument("--duration", type=float, help="stop after this many seconds of party time")
    ap.add_argument("--seed", type=int, help="random seed (reproducible runs)")
    ap.add_argument("--no-report", action="store_true", help="write the log but not the report")
    return ap


def make_report(log_path: Path) -> int:
    """Write the .md and .html reports for a log and print where they are."""
    from party.report.render import generate_report

    try:
        # The packaged party.exe writes Markdown only, so it never asks for pandoc.
        res = generate_report(log_path, REPORT_DIR, pandoc=not getattr(sys, "frozen", False))
    except (OSError, ValueError, KeyError) as e:
        print(f"Could not write the report: {e}", file=sys.stderr)
        return 1
    print(f"Report (Markdown): {res.markdown}")
    if res.html:
        print(f"Report (HTML):     {res.html}")
    for m in res.messages:
        print(m, file=sys.stderr)
    return 2 if res.messages else 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    if args and args[0] == "report":
        if len(args) != 2:
            print("Usage: party report <log file>", file=sys.stderr)
            return 1
        if not Path(args[1]).is_file():
            print(f"Log file not found: {args[1]}", file=sys.stderr)
            return 1
        return make_report(Path(args[1]))

    opts = _parser().parse_args(args)
    try:
        cfg = load_config(opts.config)
    except (ConfigError, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    duration = opts.duration or cfg.sim.duration_seconds or None
    if opts.headless and duration is None:
        duration = HEADLESS_DEFAULT_SECONDS
        print(f"Headless run with no --duration: using {duration:.0f} seconds.")

    from party.report.events import open_recorder, stamp

    started = datetime.now()
    log_path = LOG_DIR / f"party-{stamp(started)}.jsonl"
    try:
        rec = open_recorder(log_path, started)
    except OSError as e:
        print(f"Cannot write the log file {log_path}: {e}", file=sys.stderr)
        return 1
    try:
        if opts.headless:
            from party.sim.sim import Simulation

            sim = Simulation(cfg, seed=opts.seed, log=rec)
            for _ in range(round(duration * 30)):
                sim.step(1 / 30)
            sim.finish()
        else:
            from party.ui.app import run  # imported late: the sim itself never needs pygame

            run(cfg, seed=opts.seed, windowed=opts.windowed, log=rec, duration=duration)
    finally:
        rec.out.close()
    print(f"Log: {log_path.resolve()}")
    return 0 if opts.no_report else make_report(log_path)


if __name__ == "__main__":
    raise SystemExit(main())
