"""Build the engine into a standalone folder with PyInstaller.

Usage: uv run python scripts/build_engine.py [--out packaging/dist]
The result is <out>/instafind-engine/, holding the `instafind-engine` program (`.exe` on Windows).
PyInstaller cannot cross-compile, so run this on the platform you are packaging for.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def folder_size_mb(path: Path) -> float:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 1e6


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "packaging" / "dist")
    args = parser.parse_args()

    work = ROOT / "packaging" / "build"
    command = [
        "uv", "run", "--with", "pyinstaller", "pyinstaller",
        str(ROOT / "packaging" / "engine.spec"),
        "--noconfirm", "--distpath", str(args.out), "--workpath", str(work),
    ]  # fmt: skip
    if subprocess.run(command, cwd=ROOT / "packaging").returncode != 0:
        sys.exit("PyInstaller failed")
    shutil.rmtree(work, ignore_errors=True)
    built = args.out / "instafind-engine"
    print(f"built {built} ({folder_size_mb(built):.0f} MB)")


if __name__ == "__main__":
    main()
