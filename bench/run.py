"""Run the search benchmark.

Usage: python -m bench.run [--corpus bench/corpus] [--queries bench/queries.jsonl]
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if not __package__:  # run as `python bench/run.py`
    sys.path.insert(0, str(ROOT))

from bench.harness import index_model, run_benchmark  # noqa: E402
from bench.queries import QueryError, check_documents, load_queries  # noqa: E402
from bench.report import save, to_markdown  # noqa: E402
from engine.api.real import TEXT_MODEL  # noqa: E402
from engine.contracts import ReadPages  # noqa: E402

BENCH = ROOT / "bench"


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def _engine_readers() -> Mapping[str, ReadPages]:
    from engine.readers import READERS

    return READERS


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpus", type=Path, default=BENCH / "corpus")
    parser.add_argument("--queries", type=Path, default=BENCH / "queries.jsonl")
    parser.add_argument("--models-dir", type=Path, default=ROOT / "models")
    parser.add_argument("--out", type=Path, default=BENCH / "reports")
    parser.add_argument("--repeat", type=_positive, default=5, help="timings per query")
    parser.add_argument(
        "--index", type=Path, help="search a copy of this engine data folder; skips indexing"
    )
    args = parser.parse_args(argv)

    try:
        queries = load_queries(args.queries)
        check_documents(queries, args.corpus, args.queries)
    except QueryError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    model_dir = args.models_dir / TEXT_MODEL
    if not model_dir.exists():
        print(
            f"error: model not found at {model_dir}. Run: python scripts/fetch_models.py",
            file=sys.stderr,
        )
        return 1

    if args.index and (made_by := index_model(args.index)) != TEXT_MODEL:
        print(f"error: {args.index} was made by {made_by}, not {TEXT_MODEL}", file=sys.stderr)
        return 1

    from engine.models.onnx_text import OnnxTextEmbedder  # heavy import

    result = run_benchmark(
        args.corpus,
        queries,
        OnnxTextEmbedder(model_dir),
        _engine_readers(),
        args.repeat,
        args.index,
    )
    settings = {
        "corpus": str(args.corpus),
        "queries": str(args.queries),
        "model": TEXT_MODEL,
        "repeat": args.repeat,
        "index": str(args.index) if args.index else None,
    }
    json_path, md_path = save(result, args.out, settings)
    print(to_markdown(result))
    print(f"saved {json_path}\nsaved {md_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
