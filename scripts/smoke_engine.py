"""Run the engine the way the app does and check that it indexes and finds real files.

Usage: uv run python scripts/smoke_engine.py [path to built engine]
Without a path it runs the engine from source. Everything happens in a temporary folder.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from demo_pdf import DemoPage, build
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 90.0


def write_samples(folder: Path) -> None:
    folder.mkdir()
    pdf, _ = build([DemoPage("Deadlocks", "Processes wait for each other in a circle.")])
    (folder / "systems.pdf").write_bytes(pdf)
    scan = Image.new("RGB", (1000, 300), "white")
    font = ImageFont.load_default(size=40)
    ImageDraw.Draw(scan).text((50, 100), "photosynthesis makes glucose", fill="black", font=font)
    scan.save(folder / "scan.pdf")  # a page that is only a picture


class Client:
    """Talks to a running engine."""

    def __init__(self, url: str) -> None:
        self.url = url

    def call(self, path: str, body: dict | None = None) -> bytes:
        data = json.dumps(body).encode() if body is not None else None
        with urllib.request.urlopen(self.url + path, data, timeout=30) as response:
            return response.read()

    def wait_for(self, query: str, file: str) -> dict:
        """Search until `file` comes up as a page (not just by name)."""
        started = time.monotonic()
        while time.monotonic() - started < TIMEOUT:
            for hit in json.loads(self.call("/search", {"query": query}))["results"]:
                if hit["title"] == file and hit["page"]:
                    print(f"found {file} for {query!r} after {time.monotonic() - started:.1f} s")
                    return hit
            time.sleep(0.25)
        raise SystemExit(f"{file} was not found for {query!r} within {TIMEOUT:.0f} s")

    def check(self, folder: Path) -> None:
        """Index sample files in `folder`; find a text page and a scanned one."""
        write_samples(folder)
        self.call("/settings", {"folders": [str(folder)], "paused": False})
        hit = self.wait_for("processes waiting in a circle", "systems.pdf")
        if not hit["highlight"] or not self.call(hit["thumbnail"]).startswith(b"\x89PNG"):
            raise SystemExit("the result has no highlight or thumbnail")
        self.call("/open-pdf", {"path": str(folder / "scan.pdf")})  # OCR even on battery
        self.wait_for("glucose", "scan.pdf")


class Engine(Client):
    """An engine started here, and stopped the way the app stops it."""

    def __init__(self, command: list[str], data_dir: Path) -> None:
        args = ["--port", "0", "--data-dir", str(data_dir), "--models-dir", str(ROOT / "models")]
        self.process = subprocess.Popen(
            [*command, *args, "--exit-on-stdin-close"],
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        super().__init__(self.process.stdout.readline().rsplit(" ", 1)[-1].strip())

    def stop(self) -> None:
        self.process.stdin.close()
        self.process.wait(timeout=60)


def main() -> None:
    built = [str(Path(arg).resolve()) for arg in sys.argv[1:2]]
    command = built or [sys.executable, "-m", "engine.api"]
    with tempfile.TemporaryDirectory(prefix="instafind-smoke-") as tmp:
        engine = Engine(command, Path(tmp) / "data")
        try:
            engine.check(Path(tmp) / "docs")
        finally:
            engine.stop()
    print("engine works")


if __name__ == "__main__":
    main()
