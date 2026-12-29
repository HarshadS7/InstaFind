# Architecture

Two processes: the Tauri app (window, tray, hotkey, viewer) and a Python engine that the app starts.
They talk over HTTP on 127.0.0.1. The contracts are in `engine/contracts.py` and section 4 of
[plan.md](plan.md).

```
 folders ─► scan ─► scheduler ─► readers ─► indexer ─► SQLite + vectors ─► searcher ─► API ─► app
            walker   priorities   pdf, docx   chunks,      keyword and        fusion,
            watcher  power, idle  pptx, text  figures,     vector indexes     figures
                                  images      OCR
```

| Package | Job |
|---|---|
| `engine/scan` | Walk the user's folders and follow changes |
| `engine/readers` | File → `PageRecord`s. `READERS` maps extensions to readers |
| `engine/index` | What to index next (`scheduler`), and writing it (`indexer`, `chunking`, `figures`) |
| `engine/models` | ONNX models behind small interfaces: embedder, reranker, OCR |
| `engine/store` | SQLite with FTS5 keyword indexes, and the usearch vector index |
| `engine/search` | Query → ranked results |
| `engine/api` | HTTP server, settings, thumbnails, word highlights |

## Indexing tiers

| Tier | What | When |
|---|---|---|
| 0 | File names | At once |
| 1 | Page text, chapters, captions | As soon as the file is read, newest first |
| 2 | Embeddings, OCR | Plugged in or idle; right away for a PDF the user opens |

Jobs are small (a few pages), so urgent work never waits behind a whole book. Within a priority, one
file is finished, scans included, before the next begins. Pausing stops everything except files the
user opens.

## Search

Four rankings are merged with reciprocal rank fusion: page keywords (BM25), chunk similarity, file
names matching every word, and file names matching any word. When the query asks for a picture
("diagram", "figure", …) figure captions join as a fifth. A scope (one document, some folders) is
applied inside each ranking, so nothing outside it takes up places.

Filler words ("i remember something about…") are ignored. A page is shown only if its meaning is close
to the query or it has most of the query's words, so a search can find nothing. The limits are in
`SearchConfig`; check a change to them with `bench/conversational.jsonl`. Results are one per file,
with the file's other matching pages listed, except when searching inside one document.

## Rules worth knowing

- **One lock.** The store and the vector index are not thread-safe. Searches and index writes share
  the indexer's lock; slow work (embedding, OCR) happens outside it.
- **PDFium is not thread-safe**, even across documents. Hold `readers/pdfium.LOCK` around every call.
- **Boxes** are in page units with the origin at the top-left of the page *as shown*, after
  cropping and rotation. PDFium does the conversion, which matches what pdf.js draws.
- **The vector file lags behind the database**, which is saved at every step. It is saved once
  indexing goes quiet and before the engine quits. At the next start `Indexer.repair` re-queues
  whatever a crash lost.
- **Vectors belong to one model.** The database records which text model made them. If it changes,
  `Indexer.use_model` drops them and every page is embedded again in the background.
- **Files are the truth.** Everything in the data folder can be deleted and rebuilt.
- **No network.** The engine binds to 127.0.0.1, rejects other web pages by `Host` and `Origin`, and
  serves only files that are in the index.

## Adding a file type

Write a reader that yields `PageRecord`s, add it to `READERS` in `engine/readers/__init__.py`, and
test it. Set `has_text_layer=False` on pages that need OCR; `readers/render.py` must be able to draw
them.
