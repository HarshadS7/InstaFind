# Search quality work: LLM handoff

## Product context

InstaFind is a local document search app. A user describes an idea in natural language, and the app should find the relevant document and open the exact page or location. Search quality is the main unfinished product area.

## User-reported problems

- Search returned too many weak or irrelevant results.
- Semantic search struggled with large files and large folders.
- Conversational, partial-memory queries did not reliably find the intended content.
- Diagrams and other visual content were poorly searchable.

## Work completed in the conversation

The first two issues were investigated and addressed. The changes reported as completed were:

- Added relevance filtering so weak matches are omitted; six tested off-topic queries returned no results.
- Removed common conversational filler from keyword matching and improved semantic weighting.
- Added prefix matching for partially remembered words.
- Grouped results by file, showing the best page and up to five alternate matching pages for PDFs; exact duplicate copies are hidden.
- Changed indexing order so a file, including its scans, is completed before moving to the next file.
- Saved the index when indexing becomes idle and during orderly shutdown; added startup repair for indexing data lost after a crash.
- Removed stale pre-OCR chunks from scanned pages, which had been polluting semantic search.

## Measurements reported

Evaluation used a development index with 12,623 pages and 24 conversational queries. The cutoff was selected using this same small query set, so results may be optimistic and should be checked on new examples.

| Metric | Before | After |
| --- | ---: | ---: |
| Off-topic queries correctly showing no results | 0/6 | 6/6 |
| Expected page in top 5 | 71% | 79% |
| Expected page in top 10 | 83% | 79% |
| Expected page at rank 1 | 58% | 58% |

The change traded some deep-list recall for cleaner results: five of the 24 queries no longer surfaced the expected page at all, whereas previously it was often around rank 8–15. The first-rank metric did not improve. Better conversational retrieval remains necessary.

## Verification and operational note

The conversation reports 210 passing tests, a real-engine check, and a browser preview using the development data. The new result UI was checked for a no-results state and for opening the selected page (page 332 in that preview).

The engine had to be restarted to load the new backend code. The restart command given was:

```powershell
uv run python -m engine.api
```

The first startup upgrades the index. The packaged-app shutdown save path was not verified in the conversation; code compiled and orderly engine shutdown was checked through the same mechanism.

## Corrections to preserve

- An early diagnosis said 49 pages had lost vectors. This was corrected: the vectors were still in the running engine's memory and had not been saved yet. Do not describe those 49 pages as confirmed lost data.
- A real save-risk remained because persistence previously occurred only every 200 jobs. The reported fix saves when indexing goes idle and on orderly shutdown, with startup repair for crash recovery.
- The initial scheduler finding was that large files finished late because pages were spread across turns. The reported fix prioritizes finishing one file at a time.

## Recommended next work

1. Improve conversational search using new failure cases. The conversation recommends adding 10–15 real queries, with the expected document/page, to `conversational.jsonl` before tuning further.
2. Re-evaluate with held-out queries so thresholds are not assessed only on the set used to choose them. Track no-result precision, top-1, top-5, and top-10.
3. Investigate diagrams separately: search embedded labels and nearby text, include Office images/charts/tables/connectors, and address OCR/caption ordering. The conversation found captions on about 20% of 12,286 images, and Office pictures were not indexed; visual-model support was not implemented.
4. Consider a larger text embedding model or visual model only after measuring remaining failures; a visual model was estimated to add about 250 MB against a 200 MB installer target.

## Guidance for the next LLM

Treat the fixes and measurements above as reported conversation state, not independently re-verified current repository state. Inspect the current code and git status before making further edits. Avoid reverting or duplicating the completed search, grouping, indexing, and persistence work. Prioritize reproducible user queries and preserve the installer-size constraint when proposing models.

## Held-out check (29 December 2026)

`bench/conversational_heldout.jsonl` has 32 new conversational queries and 8 off-topic ones, on topics
the development index covers. The current build puts the expected page first for 17 of 32 and in the
top 5 for 26 of 32, and shows nothing for 6 of 8 off-topic queries.

Tried in simulation on both sets, and not adopted:

- Other dense weights, similarity cutoffs and coverage cutoffs: each gains some queries and loses others.
- One score from meaning and rarity-weighted word overlap: first place went from 14 to 17 of 24 on the
  tuning set, but only from 17 to 18 of 32 on the held-out set.
- Picking each file's lead page by that score: 14 to 16 of 24 on the tuning set, 17 to 15 of 32 held out.
- jina-reranker-v1-tiny on 48-word passages, with weaker candidates let in: top 5 went from 26 to 27 or
  28 of 32 held out, but one more off-topic query got results, for about 100 ms and a 33 MB model.

With candidates loosened, the expected page was among the first 20 for all 56 queries, so the problem is
ranking, not recall. A different text embedding model was measured next.

## New text model (29 December 2026)

Models compared by exact search over the whole development index (56 queries, both sets). Speed is on an
i5-12500H with 4 threads.

| Model (int8) | Size | Query | Chunks/s | First | Top 5 | Top 20 | MRR |
|---|---|---|---|---|---|---|---|
| bge-small-en-v1.5 (before) | 34 MB | 2.7 ms | 25 | 26 | 44 | 51 | 0.58 |
| snowflake-arctic-embed-xs | 23 MB | 1.5 ms | 52 | 28 | 43 | 49 | 0.61 |
| snowflake-arctic-embed-s | 34 MB | 3.0 ms | 27 | 30 | 42 | 52 | 0.63 |
| **mdbr-leaf-ir, first 384 numbers** | 23 MB | 1.4 ms | 53 | 29 | 46 | 53 | 0.64 |

granite-embedding-small-r2 (52 MB, 15 chunks/s) and bge-base (110 MB, 12 chunks/s) were timed and
dropped for size and speed. gte-small was timed only: the same size and speed as bge-small.

mdbr-leaf-ir is now the text model. Other changes made with it:

- Vectors are stretched over the whole int8 range and a search looks at 256 candidates, not 64. The best
  match is missed for 3 of 70 queries instead of 7, for about 1 ms.
- Snippets are made only for the rows shown.
- The app waits 60 ms after a key press before searching, not 120 ms.

| Whole app | Before | After |
|---|---|---|
| Expected page first | 31 of 56 | 35 of 56 |
| Expected page in top 5 | 45 of 56 | 46 of 56 |
| Off-topic queries showing nothing | 12 of 14 | 12 of 14 |
| Median search | 23 ms | 18 ms |
