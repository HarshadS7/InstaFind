# InstaFind: Project Plan

_Version 1 · 15 December 2026 · Living document: update it when plans change._

---

## 1. What we're building (v1)

**InstaFind** is an offline Windows app:

1. Press a hotkey.
2. Type what you remember.
3. Press Enter.

It opens the right file at the right page, with the matching text or figure highlighted.

### In v1

| Area | What it does |
|---|---|
| **Search bar** | Global hotkey (default Alt+Space); results appear as you type; Enter opens the top result |
| **What it searches** | File names and folders; text inside PDF, DOCX, PPTX and TXT/MD; scanned PDF pages (OCR); diagrams and figures inside PDFs; standalone images |
| **How it searches** | Keywords + meaning combined, so "Theorem 4.2" and "diagram of two processes stuck waiting" both work |
| **Results** | File name, page number, chapter name, a short snippet and a page thumbnail |
| **Viewer** | Opens at the page, highlights the matching words or figure box, and has "next / previous match" |
| **Indexing** | Usable within about a minute of install. Deeper indexing runs in the background, only when the laptop is idle or plugged in. Updates when files change. |
| **Settings** | Choose folders, pause indexing, see index status |
| **Privacy** | Runs fully offline; no network calls at all |
| **Install** | One Windows installer; starts with Windows and lives in the tray |

### Not in v1 (on purpose)

- Languages other than English
- Audio and video
- AI chat or written answers
- Mac or Linux
- Whole-drive indexing that needs admin rights (v1 covers user folders)
- Cloud sync
- A phone app

### What "done" means for v1

| Metric | Target | Measured on |
|---|---|---|
| Right page in the top 5 (text questions) | ≥ 85% | Our benchmark set |
| Right page in the top 5 (diagram and scanned-page questions) | ≥ 70% | Our benchmark set |
| Search time, p95 | < 200 ms | Reference laptop (4-core CPU, 8–16 GB RAM, no GPU) |
| Time until first useful search after install | < 60 s | User folders on the reference laptop |
| Highlight lands on the right figure | ≥ 70% | Labelled figure boxes |
| Memory while idle | < 300 MB | Task Manager |
| Installer size | < 200 MB | Built installer |

The targets get re-checked after the Phase 0 baseline and adjusted to real numbers.

---

## 2. How it fits together

```
 ┌──────────────── app/ (Tauri + React + pdf.js) ────────────────┐
 │  hotkey · search bar · results · viewer + highlight · settings│
 └───────────────────────────────┬───────────────────────────────┘
                                 │  local API (localhost only)
 ┌───────────────────────────────▼───────────────────────────────┐
 │ engine/api      → request handling, status, settings          │
 │ engine/search   → keyword + meaning + fusion + rerank + visual │
 │ engine/index    → tiers, scheduling, query-time deep indexing  │
 │ engine/models   → ONNX model wrappers                          │
 │ engine/store    → SQLite (files, pages, keyword index) + vectors│
 │ engine/readers  → PDF / Office / image / text readers + OCR   │
 │ engine/scan     → folder walk + file watcher                   │
 └────────────────────────────────────────────────────────────────┘
 bench/  → test set, benchmark runner, reports
```

**Tech:** Python 3.12, ONNX Runtime, pypdfium2, RapidOCR, SQLite FTS5, usearch, Tauri v2, React + TypeScript, pdf.js, PyInstaller.

**Models:**

| Job | Model |
|---|---|
| File and folder names | potion-base-8M |
| Page text | mdbr-leaf-ir (replaced bge-small-en-v1.5 on 29 December 2026) |
| Reranking the top results | jina-reranker-v1-tiny-en |
| Page images | ColModernVBERT |
| Figure boxes | PP-DocLayout-S |
| Photos | MobileCLIP2-S2 |

Details and sources are in `docs/research.md`.

---

## 3. Workstreams

Three workstreams of about the same size. Each person owns one area from start to finish and reviews another area's pull requests, so everyone understands the whole system.

| Workstream | Owner | Owns | Reviews |
|---|---|---|---|
| **Search & Ranking** | Person A | `engine/search`, `engine/index`, `engine/models`, `engine/store` | `engine/api` |
| **App & Experience** | Person B | `app/`, `engine/api`, packaging | `bench/` and docs |
| **Data, Readers & Quality** | Person C | `engine/readers`, `engine/scan`, `bench/`, repo tooling, docs | `engine/store` |

Estimated effort: about **39–40 working days each** (section 5).

---

## 4. Contracts between workstreams

These are agreed in week 1 so all three streams can build in parallel against them. Each one lives in code as a typed dataclass or TypeScript type, plus a test.

**4.1 Reader output** (readers → store)

```python
PageRecord(
    doc_path: str, page_no: int,          # 1-based
    text: str,
    words: list[(str, BBox)],             # BBox in PDF points, page coordinates
    image_boxes: list[BBox],              # embedded images on the page
    has_text_layer: bool,                 # False → needs OCR / visual tier
    chapter: str | None,                  # from PDF outline / bookmarks
    page_size: (float, float),
)
```

**4.2 File record** (scan → store)

```python
FileRecord(path, name, ext, size, mtime, folder)
```

Scan events: `created | modified | deleted | moved(old, new)`.

**4.3 Search call** (search → api)

```python
search(query: str, scope: Scope | None = None, limit: int = 20) -> list[Result]

Result(
    path, page, title, chapter, snippet, score,
    kind: "file" | "text" | "figure" | "image",
    highlight: { boxes: list[BBox], page_size, quotes: list[{ before, text, after }] },
    thumbnail: str | None,
    other_pages: list[int],             # more matching pages of the same file, best first
)
```

**4.4 Local API** (api ↔ app)

The engine binds to 127.0.0.1 only.

| Endpoint | Purpose |
|---|---|
| `POST /search` | `{query, scope?}` → `{results, took_ms}` |
| `GET /status` | Indexing progress per tier, number of files and pages |
| `GET /settings` / `POST /settings` | Folders, pause flag |
| `POST /open-pdf` | Prioritise deep indexing of a PDF the user just opened |
| `GET /thumb/{id}` | Page thumbnail PNG |
| `GET /file?path=` | Bytes of an indexed file, with HTTP `Range` support, for the pdf.js viewer. Only files in the index are served |

**4.5 Benchmark format** (bench ↔ everyone)

```jsonc
// bench/queries.jsonl, one per line
{"id": "q017", "query": "...", "type": "text|diagram|scanned|filename",
 "answers": [{"doc": "relative/path.pdf", "page": 412, "box": [x0,y0,x1,y1]}]}
```

`bench/run.py` prints recall@1/5/10, MRR, p50/p95 latency and highlight hit rate, and saves a report to `bench/reports/`.

---

## 5. Timeline and tasks

There are 12 weeks across 5 phases. Each phase ends with a **demo** on the reference laptop. Effort is in working days.

### Phase 0: Foundations and baseline (weeks 1–2)

| Person | Tasks | Days |
|---|---|---|
| A | Store schema (files, pages, FTS5 tables); ONNX wrapper for bge-small; baseline search (BM25 + dense + RRF) on page text; first numbers | 5 |
| B | Tauri skeleton: tray icon, global hotkey, pop-up search bar; `engine/api` server stub returning mock results; app ↔ engine connection working | 5 |
| C | Repo setup (`.gitignore`, uv, pnpm, lint, pytest, GitHub Actions); test corpus (3+ large PDFs plus course files, local only, never committed); 40 benchmark queries with answer pages; `bench/run.py` | 7 |

**Demo:** hotkey opens the bar; the benchmark prints baseline accuracy and speed.

### Phase 1: In-PDF text search end to end (weeks 3–5)

| Person | Tasks | Days |
|---|---|---|
| A | Chunking strategy (page and sub-page); hybrid fusion tuning; jina-tiny reranker (batched, int8) with a time budget; `search()` implementation to contract 4.3; snippet selection | 9 |
| B | `/search` wired to the real engine; results list (title, page, chapter, snippet); pdf.js viewer that opens at the page and highlights the matched words; keyboard navigation (↑ ↓ Enter Esc) | 10 |
| C | PDF reader with pypdfium2 (text, word boxes, image boxes, outline → chapter names); folder walker → FileRecords; reader tests; expand the benchmark to 80 queries | 8 |

**Demo:** search an 800-page textbook by meaning and land on the right page with words highlighted.

### Phase 2: Diagrams and scanned pages (weeks 6–8)

| Person | Tasks | Days |
|---|---|---|
| A | ColModernVBERT ONNX export and wrapper; token pooling + compact storage; MaxSim over candidate pages; PP-DocLayout figure boxes; choosing the best box from the similarity map | 12 |
| B | Figure highlight overlay in the viewer; page thumbnails in results; "next / previous match"; search inside the currently open PDF | 9 |
| C | RapidOCR integration and detection of scanned pages; page render and thumbnail cache; label figure boxes for all diagram queries; OCR accuracy check on scanned course files | 9 |

**Demo:** "diagram showing deadlock between two processes" → right page, figure boxed.

### Phase 3: Whole laptop (weeks 9–10)

| Person | Tasks | Days |
|---|---|---|
| A | Tier scheduler (idle and plugged-in detection, priority queue); query-time deep indexing of candidate pages; incremental updates and deletes; index compaction | 9 |
| B | Settings screen (folders, pause); index status in tray and bar; first-run onboarding; open in external PDF viewer as an option | 7 |
| C | File watcher (watchdog) → scan events; DOCX, PPTX, TXT/MD and image readers; filename and folder embeddings (potion); `rg.exe` exact-text fallback for unindexed text files; photo search with MobileCLIP2 | 9 |

**Demo:** fresh install → usable search in under a minute → deeper results appear as indexing continues.

### Phase 4: Polish and ship (weeks 11–12)

| Person | Tasks | Days |
|---|---|---|
| A | Performance pass to hit the p95 target; memory pass; verify the engine makes no network calls; final benchmark report | 4 |
| B | Installer (PyInstaller engine + Tauri bundler); start with Windows; crash logs; clean-machine install test | 8 |
| C | README, user guide, architecture doc; demo video; QA pass on 2+ laptops with a bug list; benchmark results write-up | 7 |

**Demo:** install from scratch on a laptop that has never seen the project.

### Effort totals

| Person | P0 | P1 | P2 | P3 | P4 | **Total** |
|---|---|---|---|---|---|---|
| A | 5 | 9 | 12 | 9 | 4 | **39** |
| B | 5 | 10 | 9 | 7 | 8 | **39** |
| C | 7 | 8 | 9 | 9 | 7 | **40** |

---

## 6. Dependencies to watch

| Needs | From | By |
|---|---|---|
| Contracts 4.1–4.5 agreed | Everyone | End of week 1 |
| Benchmark set (40 queries) | C | End of week 2, before A tunes anything |
| PDF reader | C | Mid week 3, so A can index real pages |
| Real `search()` | A | End of week 4, for B's results UI (mock until then) |
| Figure box labels | C | Week 7, for A's highlight tuning |
| Engine as a single build | A + C | Week 10, for B's installer |

Until a dependency lands, each side works against mocks built from the contracts, so nobody is blocked.

---

## 7. Risks

| Risk | Owner | Plan B |
|---|---|---|
| ColModernVBERT too slow per page on CPU | A | Index fewer pages (only those with figures); try GPU via Windows ML; NanoVDR-style text-only queries |
| Reranker breaks the 200 ms budget | A | Rerank only the top 10, or only when the top scores are close |
| pdf.js highlight boxes don't line up with pypdfium2 coordinates | B + C | Shared coordinate test on 10 pages in week 3 |
| OCR quality poor on handwritten or low-quality scans | C | Fall back to visual-tier search for those pages; flag low-confidence OCR |
| Python engine is large inside the installer | B | Strip unused packages; Nuitka; lazy model download is **not** allowed (offline), so ship int8 models only |
| Test set too easy, so numbers look better than reality | C | Include vague, paraphrased and diagram queries written by someone who didn't write the index |

---

## 8. How we work

- **Tasks:** one GitHub issue per task row above, labelled by phase and workstream.
- **Branches:** `feat/<short-name>`, `fix/<short-name>`. No direct pushes to `main`.
- **Commits:** `feat: …`, `fix: …`, `chore: …`, `docs: …`, `test: …`. Short and professional.
- **Reviews:** every PR is reviewed by the person listed in section 3 before merging.
- **Code:** small, single-purpose modules; no duplicated logic; shared types live only in the contract files. Every module has tests.
- **Data:** course files and other copyrighted material stay local (`bench/corpus/` is gitignored). Never commit indexes, models or PDFs.
- **Sync:** short weekly call (progress, blockers, next week) and a demo at the end of each phase.
- **Numbers decide:** any change to search or ranking comes with a before/after benchmark report in the PR.

---

## 9. Open decisions

1. Reference laptop: which exact machine is the "official" one for timing?
2. Default hotkey: Alt+Space conflicts with the Windows window menu and PowerToys Run. Ctrl+Space is the alternative.
3. Name in the UI: "InstaFind" (repo name) or "Instant Find" (earlier docs)?
4. License for the repo: MIT, or keep it private until v1?

---

## 10. Status (27 December 2026)

Working end to end: folder scan and live updates, all v1 file types, OCR, hybrid search, thumbnails,
figure highlighting, viewer, settings, frozen engine with OCR.

Changed from the plan:

- **Figures** are found by caption and page layout, not by ColModernVBERT and PP-DocLayout-S. Figures
  without a caption are only boxed when they are the sole picture on a page that matches.
- **Photos** are found by the text in them; MobileCLIP2 is not in.
- **File names** use keyword search only; potion-base-8M is not in.
- The **`rg.exe` fallback** is dropped: text files are indexed directly.

Measured on an i5-12500H with 16 GB RAM, which is faster than the reference laptop:

| Metric | Target | Now |
|---|---|---|
| Search time, p95 | < 200 ms | 57 ms on a synthetic index (50,000 files, 5,000 pages) |
| Memory while idle | < 300 MB | about 160 MB (working set, small index) |
| Installer size | < 200 MB | 109 MB, OCR included |
| Right page in the top 5 | ≥ 85% text, ≥ 70% diagrams and scans | **Not measured**: needs the course corpus and real queries |
| Highlight on the right figure | ≥ 70% | **Not measured**: needs labelled figures |

Still to do:

1. Collect the course corpus and write real queries (section 4.5), then tune against them.
2. Decide on the visual model once the figure numbers are in: it adds about 250 MB or more.
3. QA on two or more laptops with real files, demo video.

Every Windows build installs the installer on GitHub's clean machine, searches with it, presses the
hotkey, starts it twice and uninstalls it (`scripts/smoke_install.py`).
