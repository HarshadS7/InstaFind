# Instant Find: Project Update

_14 December 2026 · Status: research done, starting Phase 0 (benchmark)_

## What it is

**Instant Find** is an offline Windows app that finds any file on your laptop, or any page inside a large PDF, from a description of what you're looking for. You press a hotkey, type what you remember (for example, "diagram showing deadlock between two processes"), and press Enter. It opens the right page of an 800-page textbook with the figure highlighted.

It searches text, scanned pages, images and diagrams. Everything runs on the device, so it works without internet and files never leave the laptop.

## Why it's needed

| Existing tool | Limitation |
|---|---|
| Windows Search / Everything | Matches keywords or filenames only, not meaning |
| Windows Semantic Search | Only on Copilot+ PCs (needs an NPU); finds files, not pages |
| Fenn (closest competitor) | Mac only, $249 lifetime; no figure highlighting; search quality not independently tested |
| ChatGPT / NotebookLM-style tools | Cloud-based; you upload documents and it writes an answer instead of taking you to the source |

**Our angle:** Windows on ordinary laptops; finds the exact page and figure, not just the file; under 200 ms per search; fully offline.

## How we're approaching it

**1. No "vectorise everything" step.** Embedding every file upfront is slow and drains battery. We index in tiers, from cheap to expensive:

| Tier | What it covers | Cost |
|---|---|---|
| File names and folders | Every file | Seconds |
| Keyword index per page | Every document | Cheap |
| Meaning-based (embedding) search | Folders the user actually uses, built in the background | Moderate |
| Page-image search for diagrams and scans | Only PDFs the user opens | Expensive |

At search time, the cheap tiers narrow the results to a few pages, and only those get the expensive AI treatment.

**2. Search, not chat.** This is retrieval only: it takes the user to the source and doesn't generate answers. Keyword and meaning search are combined, so exact terms ("Theorem 4.2") and vague descriptions both work.

**3. Diagrams are handled visually.** A small page-image model (ColModernVBERT) finds pages by what they look like. A layout detector (PP-DocLayout) draws the box that gets highlighted.

## Tech stack

- **App:** Tauri (Rust) for the tray icon, global hotkey and pop-up window, with React + TypeScript for the UI and pdf.js for showing pages and highlights.
- **Search engine:** Python running ONNX Runtime with small local models: bge-small for text, a small reranker, ColModernVBERT for page images, and RapidOCR for scans.
- **Storage:** SQLite (file list and keyword index) and usearch (meaning index), all as local files.

## Plan

| Phase | Goal | Status |
|---|---|---|
| 0. Benchmark | Test set of real course PDFs with ~30 questions whose correct page we already know; measure accuracy and speed | **Next** |
| 1. In-PDF search | Search one large PDF by meaning and jump to the page | Planned |
| 2. Diagrams and scans | Visual page search and figure highlighting | Planned |
| 3. Whole laptop | Background indexing of all files with live updates | Planned |
| 4. App | Hotkey search bar, viewer, installer | Planned |

Phase 0 comes first so that every model and design choice is backed by numbers measured on a normal laptop, not by vendor claims.

## Risks and open questions

- **Speed of the diagram model on a CPU.** No published figure exists for how long it takes to index one page. This is the first thing we'll measure.
- **Reranking within the time budget.** We may only rerank the top 10 results if it's too slow.
- **Whole-drive indexing needs admin rights** (the approach Everything uses). Version 1 indexes only user folders.
- **Scope.** English only for now. Audio, video and chat features are deliberately left out.

## Where I'd value your input

1. Is the focus on depth inside big PDFs, rather than covering every file type, the right call?
2. Does a benchmark-first plan make sense, or should I build a visible demo sooner?
3. Any suggestions for evaluating search quality beyond accuracy@5 and speed?

_Full research notes with sources: `docs/research.md`_
