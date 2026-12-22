"""Write the report files: Markdown always, HTML when pandoc is available."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from party.report.build import build_report
from party.report.episodes import load_log


@dataclass
class ReportResult:
    markdown: Path
    html: Path | None
    messages: list[str] = field(default_factory=list)


def find_pandoc() -> str | None:
    return shutil.which("pandoc")


def to_html(md: Path, html: Path, title: str, pandoc: str) -> str | None:
    """Convert with pandoc. Returns an error message, or None on success."""
    cmd = [pandoc, str(md), "-f", "markdown", "-t", "html5", "--standalone",
           "-M", f"pagetitle={title}", "-M", "lang=en-GB", "-o", str(html)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        return f"pandoc could not be run: {e}"
    if r.returncode != 0:
        return f"pandoc failed: {r.stderr.strip() or 'exit code ' + str(r.returncode)}"
    return None


def generate_report(log_path: str | Path, out_dir: str | Path = "reports",
                    pandoc: str | None | bool = True) -> ReportResult:
    """Build reports/<name>.md (+ .html) from a log. `pandoc=True` means look on PATH."""
    log_path = Path(log_path)
    log = load_log(log_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    md = out_dir / (log_path.stem + ".md")
    md.write_text(build_report(log), encoding="utf-8")
    result = ReportResult(md.resolve(), None)
    if pandoc is False:  # HTML not wanted
        return result
    exe = find_pandoc() if pandoc is True else (pandoc or None)
    if not exe:
        result.messages.append("pandoc was not found on the PATH, so only the Markdown report was "
                               "written. Install pandoc (https://pandoc.org) and run "
                               f"`party report {log_path}` again to get the HTML.")
        return result
    html = md.with_suffix(".html")
    title = "Party report " + datetime.fromisoformat(log.header["started"]).strftime("%d %B %Y %H:%M")
    if err := to_html(md, html, title, exe):
        result.messages.append(err + ". The Markdown report was still written.")
    else:
        result.html = html.resolve()
    return result
