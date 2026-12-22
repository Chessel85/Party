"""Build dist/party-<version>-windows.zip. Run on Windows from the project folder:

    uv run --with pyinstaller python packaging/build_zip.py
"""

import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGING = ROOT / "packaging"
DIST = ROOT / "dist"


def main() -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    work = DIST / "work"
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--console",
                    "--name", "party", "--paths", str(ROOT / "src"),
                    "--distpath", str(DIST), "--workpath", str(work), "--specpath", str(work),
                    str(PACKAGING / "launcher.py")], check=True)
    app = DIST / "party"
    for source, name in [(PACKAGING / "Run party.bat", "Run party.bat"),
                         (PACKAGING / "Run without screen.bat", "Run without screen.bat"),
                         (PACKAGING / "README.txt", "README.txt"),
                         (ROOT / "LICENSE", "LICENSE.txt"),
                         (ROOT / "sample_config.toml", "sample_config.toml")]:
        # Windows line endings, so Notepad and cmd are happy.
        (app / name).write_text(source.read_text("utf-8"), encoding="utf-8", newline="\r\n")
    archive = shutil.make_archive(str(DIST / f"party-{version}-windows"), "zip", DIST, "party")
    print(archive)


if __name__ == "__main__":
    main()
