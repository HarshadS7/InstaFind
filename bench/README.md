# Benchmark

Builds a fresh index of a corpus in a temporary folder, runs the queries through the same search
call the app uses, and reports recall@1/5/10, MRR, p50/p95 latency, highlight hit rate and index
time. Run from the repo root, with the models in `models/`:

```
python -m bench.sample   # writes bench/corpus/sample/
python -m bench.run      # reports go to bench/reports/*.local.{json,md}
```

**The sample set only checks that the pipeline works. It says nothing about search quality.** It
is a few generated text pages, and has no diagram or scanned-page queries.

## Using a real corpus

Put the documents in their own folder (under `bench/corpus/` it stays out of git; never commit
course files) and write one query per line, as in plan section 4.5:

```
{"id": "q001", "query": "...", "type": "text", "answers": [{"doc": "os/book.pdf", "page": 412, "box": [72, 100, 200, 118]}]}
```

- `type` is `text`, `diagram`, `scanned` or `filename`.
- `doc` is relative to the corpus folder; any listed answer counts as correct.
- `page` is 1-based and left out for filename queries. `box` is optional, in PDF points with the
  origin top-left; only queries with a box count towards the highlight hit rate.
- `expect` can replace `answers`: a pattern (regular expression, ignoring case), and any page whose
  text matches it is correct. Quicker to write, but looser than naming the page.
- `"type": "none"` is a query the corpus can't answer. It is correct only if nothing is found.

```
python -m bench.run --corpus bench/corpus/course --queries bench/corpus/course.jsonl
```

## Using an index you already have

`--index` searches a copy of an engine data folder, so a big corpus isn't indexed again on every run.
`conversational.jsonl` holds vaguely worded computer science questions, and some off-topic ones:

```
python -m bench.run --index data --queries bench/conversational.jsonl
```

Tune on `conversational.jsonl` only, then check on `conversational_heldout.jsonl`, which has the same
kind of questions. A change that helps only the first set is overfitting.

The default `--corpus` is all of `bench/corpus/`, so keep `--corpus` on real runs to leave the
sample files out.
