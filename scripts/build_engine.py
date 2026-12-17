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


def breakdown(folder: Path, top: int = 8) -> str:
    """Largest entries under `_internal`, so a size jump points at its cause."""
    internal = folder / "_internal"
    rows = []
    for entry in internal.iterdir() if internal.is_dir() else []:
        size = folder_size_mb(entry) if entry.is_dir() else entry.stat().st_size / 1e6
        rows.append((size, entry.name))
    rows.sort(reverse=True)
    return "\n".join(f"  {size:6.1f} MB  {name}" for size, name in rows[:top])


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
    print(breakdown(built))


if __name__ == "__main__":
    main()
