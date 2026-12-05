"""Entry point: `uv run party [config.toml]`."""

from __future__ import annotations

import sys

from party.config import ConfigError, load_config


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    windowed = "--windowed" in args
    args = [a for a in args if a != "--windowed"]
    path = args[0] if args else "sample_config.toml"
    try:
        cfg = load_config(path)
    except (ConfigError, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    from party.ui.app import run  # imported late: the sim itself never needs pygame

    run(cfg, windowed=windowed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
