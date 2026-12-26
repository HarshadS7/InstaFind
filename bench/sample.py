"""Write the small sample corpus that `queries.jsonl` asks about.

Usage: python -m bench.sample [--out bench/corpus/sample]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if not __package__:  # run as `python bench/sample.py`
    sys.path.insert(0, str(ROOT))

from scripts.demo_pdf import DemoPage, build  # noqa: E402

DOCS: dict[str, list[DemoPage]] = {
    "operating-systems.pdf": [
        DemoPage(
            "Processes and Threads",
            "A process is a program in execution with its own address space. The threads "
            "inside one process share memory and open files, so switching between them is "
            "cheap.",
        ),
        DemoPage(
            "CPU Scheduling",
            "Round robin gives every ready process a fixed time slice called a quantum. "
            "Shortest job first gives the lowest average waiting time but can starve long "
            "jobs.",
        ),
        DemoPage(
            "Deadlocks",
            "A deadlock needs four conditions at once: mutual exclusion, hold and wait, no "
            "preemption and circular wait. The banker algorithm avoids unsafe states.",
        ),
        DemoPage(
            "Virtual Memory",
            "Paging maps virtual pages to physical frames through a page table. When memory "
            "is full, the least recently used page is a good victim. Too much swapping is "
            "called thrashing.",
        ),
    ],
    "computer-networks.pdf": [
        DemoPage(
            "Transport Layer",
            "TCP is connection oriented and delivers bytes reliably and in order. UDP sends "
            "independent datagrams with no handshake and no retransmission.",
        ),
        DemoPage(
            "Routing",
            "Link state routing floods neighbour information to every router, which then "
            "runs the Dijkstra shortest path algorithm on the whole topology.",
        ),
        DemoPage(
            "Domain Name System",
            "DNS turns host names into IP addresses. A resolver asks a root server, then a "
            "top level domain server, then the authoritative server, and caches the answer.",
        ),
        DemoPage(
            "Network Security",
            "TLS encrypts traffic between client and server. A certificate signed by a "
            "trusted authority proves who the server is and stops impersonation.",
        ),
    ],
    "plant-biology.pdf": [
        DemoPage(
            "Photosynthesis",
            "Chloroplasts use sunlight to turn carbon dioxide and water into glucose and "
            "release oxygen. Chlorophyll absorbs mostly red and blue light.",
        ),
        DemoPage(
            "Transpiration",
            "Water evaporates from leaves through small pores called stomata. This pull "
            "draws more water up from the roots through the xylem vessels.",
        ),
        DemoPage(
            "Pollination",
            "Bees carry pollen from the anther of one flower to the stigma of another. Wind "
            "pollinated grasses make large amounts of light pollen instead.",
        ),
        DemoPage(
            "Seed Germination",
            "A seed sprouts when it has water, oxygen and warmth. The radicle emerges first "
            "and becomes the primary root.",
        ),
    ],
    "personal-finance.pdf": [
        DemoPage(
            "Budgeting",
            "A simple budget splits income into needs, wants and savings. Tracking expenses "
            "for a month shows where the money really goes.",
        ),
        DemoPage(
            "Compound Interest",
            "Compound interest earns interest on earlier interest. The rule of 72 estimates "
            "how many years an investment takes to double.",
        ),
        DemoPage(
            "Insurance",
            "A premium buys protection against a large loss. A higher deductible lowers the "
            "premium because you pay more of each claim yourself.",
        ),
        DemoPage(
            "Income Tax",
            "Progressive tax rates apply in slabs, so only the income inside a higher slab "
            "is taxed at the higher rate.",
        ),
    ],
}


def write_sample(out_dir: Path) -> list[Path]:
    """Write every sample PDF into `out_dir` and return their paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, pages in DOCS.items():
        path = out_dir / name
        path.write_bytes(build(pages)[0])
        paths.append(path)
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "bench" / "corpus" / "sample")
    args = parser.parse_args()
    for path in write_sample(args.out):
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
