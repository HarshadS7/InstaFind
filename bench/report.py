"""Summarise a benchmark run, and save it as JSON and Markdown."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from bench import metrics
from bench.harness import BenchResult, Outcome
from bench.queries import QUERY_TYPES

KS = (1, 5, 10)


@dataclass(frozen=True, slots=True)
class Summary:
    name: str  # a query type, or "overall"
    queries: int
    recall: dict[int, float]
    mrr: float
    p50_ms: float
    p95_ms: float
    highlight_hit_rate: float | None  # None when no query has an answer box


def summarise(name: str, outcomes: Sequence[Outcome]) -> Summary:
    ranks = [o.rank for o in outcomes]
    latencies = [ms for o in outcomes for ms in o.latencies_ms]
    hits = [o.highlight_hit for o in outcomes if o.highlight_hit is not None]
    return Summary(
        name,
        len(outcomes),
        {k: metrics.recall_at_k(ranks, k) for k in KS},
        metrics.mrr(ranks),
        metrics.percentile(latencies, 50),
        metrics.percentile(latencies, 95),
        sum(hits) / len(hits) if hits else None,
    )


def summaries(result: BenchResult) -> list[Summary]:
    """One row per query type present, then the overall row."""
    groups = {t: [o for o in result.outcomes if o.type == t] for t in QUERY_TYPES}
    rows = [summarise(name, group) for name, group in groups.items() if group]
    return [*rows, summarise("overall", result.outcomes)]


def to_markdown(result: BenchResult) -> str:
    header = ["type", "queries", *(f"recall@{k}" for k in KS), "MRR", "p50 ms", "p95 ms"]
    header.append("highlight hit")
    lines = [
        "# Benchmark report",
        "",
        f"Indexed {result.index.files} files, {result.index.pages} pages "
        f"in {result.index.seconds:.2f} s.",
        "",
        f"| {' | '.join(header)} |",
        f"|{'---|' * len(header)}",
    ]
    for s in summaries(result):
        hit = "-" if s.highlight_hit_rate is None else f"{s.highlight_hit_rate:.2f}"
        cells = [s.name, str(s.queries), *(f"{s.recall[k]:.2f}" for k in KS), f"{s.mrr:.2f}"]
        cells += [f"{s.p50_ms:.1f}", f"{s.p95_ms:.1f}", hit]
        lines.append(f"| {' | '.join(cells)} |")
    missed = [
        o for o in result.outcomes if o.rank is None or o.rank > 1 or o.highlight_hit is False
    ]
    if missed:
        lines += ["", "## Not first, or highlight missed", ""]
        lines += [
            f"- {o.id} ({o.type}): rank {o.rank or 'not found'}, "
            f"highlight {'missed' if o.highlight_hit is False else 'ok or n/a'}: {o.query}"
            for o in missed
        ]
    if result.index.failed:
        lines += ["", "## Files that could not be read", ""]
        lines += [f"- {failure}" for failure in result.index.failed]
    return "\n".join(lines) + "\n"


def save(result: BenchResult, out_dir: Path, settings: dict[str, object]) -> tuple[Path, Path]:
    """Write `<timestamp>.local.json` and `.local.md` (gitignored) into `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    json_path = out_dir / f"{stamp}.local.json"
    md_path = out_dir / f"{stamp}.local.md"
    payload = {
        "settings": settings,
        "index": asdict(result.index),
        "summary": [asdict(s) for s in summaries(result)],
        "queries": [asdict(o) for o in result.outcomes],
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_path.write_text(to_markdown(result), encoding="utf-8")
    return json_path, md_path
