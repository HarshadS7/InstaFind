
"""Benchmark runner for Instant Find."""

import json
from pathlib import Path


BENCHMARK_FILE = Path(__file__).with_name("queries.jsonl")


def load_queries():
    if not BENCHMARK_FILE.exists():
        raise FileNotFoundError(f"Missing benchmark file: {BENCHMARK_FILE}")

    queries = []

    with BENCHMARK_FILE.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                item = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid JSON on line {line_number}: {error}"
                ) from error

            required = {"id", "query", "expected_path", "expected_page"}
            missing = required - item.keys()

            if missing:
                raise ValueError(
                    f"Line {line_number} is missing: {', '.join(missing)}"
                )

            queries.append(item)

    return queries


def main():
    queries = load_queries()

    print("INSTANT FIND — BENCHMARK")
    print("------------------------")
    print(f"Total benchmark queries: {len(queries)}")

    for item in queries:
        print(f"{item['id']}: {item['query']}")

    print("\nBenchmark data loaded successfully.")
    print("Search integration will be connected once the search API is ready.")


if __name__ == "__main__":
    main()
