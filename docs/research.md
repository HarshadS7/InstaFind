# Instant Find: Research and Stack Decisions

_Compiled 2026-12-14. Most numbers come from model cards, vendor docs, or single blog posts. Anything marked **(self)** was reported by the author, and **(unverified)** means we couldn't confirm it at the source. The Phase 0 benchmark (section 8) decides anything we haven't measured on our own hardware._

---

## 1. Positioning

| Product | Scope | Gap we fill |
|---|---|---|
| Windows Semantic Search | Copilot+ PCs only (needs an NPU); file-level, PDFs included | Works on ordinary laptops; finds the page and figure, not just the file. Page-level PDF search is unconfirmed, and no 2026 status was found. |
| Fenn (Mac, paid) | Pinpoints pages and frames inside PDFs, slides, video | Closest competitor, but Mac only. |
| Everything (voidtools) | Instant filename search on Windows | Doesn't search by meaning or inside files. |
| Ferret, Kensaku, DeskSearch, Dotient | Local hybrid or semantic search, some OCR | Early-stage; none searches diagrams or highlights figures. |
| AnythingLLM, GPT4All LocalDocs, NotebookLM | Chat with documents you pick | Writes an answer instead of taking you to the page; not system-wide; NotebookLM is cloud. |

**What sets us apart:** we run on ordinary Windows laptops, find the exact page and figure inside huge PDFs (scanned pages and diagrams included), and target three interactions and under 200 ms per query.

### 1b. Fenn, our closest competitor

**What Fenn is** (from its own site, Dec 2026, unless marked):
- **Platform:** Mac only, Apple silicon only. No Windows plans mentioned.
- **Scope:** searches inside 120+ file types: Office, Adobe, audio, video, Notes, Mail, Notion, code, scanned PDFs. Claims to find "the exact page, timestamp, or screen".
- **Extras:** private AI chat with citations, "agentic search", auto-organize folders, AI renaming, duplicate finder, file anonymizer, export to CSV, search your Mac from your iPhone.
- **Price:** $9/month (billed yearly), $249 lifetime for one Mac, $999 for five.
- **Privacy:** says files never leave the Mac and it works offline. It never names the AI models it uses (a gap reviewers flagged).

**What nobody has shown:**
- No independent test of its search quality exists (Pipeline Monk).
- No published indexing time, battery cost, or index size.
- No mention of highlighting the matching figure or region on the page.
- How search is triggered (hotkey or window) isn't described.

**How we win: go deep and fast instead of wide**

Fenn is a big all-in-one Mac toolbox. We are a sharp, fast tool for one job: finding the exact spot inside big documents.

| # | What we do | Why it beats Fenn |
|---|---|---|
| 1 | **Windows, any laptop**: no Copilot+ chip, no GPU, runs on 8 GB RAM | Fenn can't reach Windows users at all |
| 2 | **Highlight the exact figure or paragraph**, not just open the page | Fenn only claims the page |
| 3 | **Usable seconds after install**: the cheap tiers come first; deep indexing runs in the background only when idle or plugged in | Fenn publishes nothing on indexing time or battery |
| 4 | **Hotkey bar with results while you type**, opens in your own PDF viewer at the right page | Speed is the whole pitch |
| 5 | **Big-PDF features**: results show the chapter name (from the PDF's bookmarks) and a page thumbnail; "next/previous match" like Ctrl+F but by meaning; search inside one open PDF; "find figures like this one" | Built for textbooks, papers, manuals and legal bundles, not for every file type |
| 6 | **Open about quality**: name every model; publish our benchmark (accuracy and speed) and the test set | Reviewers criticised Fenn for not naming its models |
| 7 | **Privacy you can check**: no network access at all; the core is open source | Fenn's privacy is a promise; ours can be verified |
| 8 | **Light**: no chatbot or LLM inside, so it fits in a small download and little RAM | Fenn's agent features push RAM requirements up |
| 9 | **Cheaper**: free core, small paid upgrade later | Fenn costs $108/year or $249 |
| 10 | **Later: an MCP server** so Claude and other AI agents can use the local index | Makes the index useful beyond our own UI |

**What we deliberately don't copy (for now):** audio and video search, AI chat, file organizing and renaming, a phone app. Each one is a separate product's worth of work and dilutes the speed pitch.

Sources: [Fenn site](https://www.usefenn.com/) · [Pipeline Monk review](https://pipelinemonk.com/tools-reviews/local-ai-file-search-mac-compared/) · [Dhito comparison (made by a competitor)](https://dhito.io/blog/best-local-ai-file-search-apps-mac-2026/)

---

## 2. Architecture: tiered, lazy indexing

| Tier | Content | Scope | Engine |
|---|---|---|---|
| 0 | Filename, path, extension, size, modified time | Every file | SQLite table |
| 0b | Embeddings of filenames and paths | Every file | potion-base-8M (static) → usearch |
| 1 | Keyword index of text, **per page** | Every text-bearing doc | SQLite FTS5 |
| 2 | Dense embeddings of text chunks | User content folders, recent and most-opened first, run when idle or plugged in | bge-small-en-v1.5 → usearch (int8) |
| 3 | Visual page embeddings and OCR | Pages with figures or no text layer, in PDFs the user opens or pins | ColModernVBERT; RapidOCR |

**At query time:** keyword (BM25) search and vector search run in parallel, then reciprocal rank fusion (k=60) combines them. Optionally, a small cross-encoder reranks the top 10–30. If a PDF isn't deeply indexed, we take the top candidate pages from tiers 0–1 and embed only those on the spot, then cache the result.

---

## 3. Text models

| Role | Pick | Why | Alternative |
|---|---|---|---|
| Cheap tier (paths, coarse recall) | **potion-base-8M** (Model2Vec, 7.6M, MIT) | A lookup table rather than a neural network, so it embeds at close to disk speed | potion-base-32M |
| Main embedder | **bge-small-en-v1.5** (33M, 384-d, 512 tokens, MIT, ONNX) | Retrieval score 51.68; small; mature | snowflake-arctic-embed-s (51.98, Apache-2.0) |
| Reranker | **jina-reranker-v1-tiny-en** (33M, BEIR 48.54, Apache-2.0, ONNX) | Small, 8k context | ms-marco-MiniLM-L6-v2 (22.7M, BEIR 48.64) |

**Changed 2026-12-29:** the main embedder is now **mdbr-leaf-ir** (23M, Apache-2.0, ONNX; BEIR 53.55
against 51.65 for bge-small **(self)**). It also did better on our own queries; see
`docs/search-quality-context.md`.

**Decided 2026-12-14: English only for now.** If we add other languages later, the main embedder becomes bekko-embedding-v1-a25m (25M active parameters, MIT, ONNX; MMTEB retrieval 57.5 **(self)**) or multilingual-e5-small.

**Rejected:**
- EmbeddingGemma-300m: Gemma license terms; too slow for millions of chunks.
- nomic-v2-moe: 305M active parameters.
- bge-reranker-v2-m3: ~10 s per 20 candidates on a laptop CPU **(self)**.

**Risk:** one source reports MiniLM reranking at ~50 ms per pair, unbatched **(self)**. Batched int8 should be far faster. We measure this; if it doesn't fit the budget, we rerank only the top 10 or only on ambiguous queries.

---

## 4. Visual tier and highlighting

| Role | Pick | Numbers | License |
|---|---|---|---|
| Page retriever | **ColModernVBERT** (~250M, multi-vector) | ViDoRe nDCG@5: v1 81.2, v2 56.0; query encode ~20 ms on CPU **(self)** | MIT |
| Standalone photos | **MobileCLIP2-S2** (ONNX) | 77.2% ImageNet zero-shot; tiny | check Apple repo |
| Figure boxes | **PP-DocLayout-S/M** | mAP@0.5 70.9 / 75.2; 14.5 ms / 60 ms CPU (Xeon) | check; needs ONNX export (unverified) |
| OCR | **RapidOCR** (PaddleOCR models on ONNX Runtime) | No clean per-page benchmark; measure it | Apache-2.0 |

- **Unknown: per-page indexing cost.** No source gives it for ColModernVBERT. One listing claims ~200 ms per page on CPU **(unverified)**. This is the single most important number to measure.
- **Storage:** about 1,135 vectors × 128 dims per page, roughly 290 KB at fp16. Pooling tokens at a factor of 3 (<3% loss on text ColBERT) and then binarizing brings that to a few KB. At our scale (hundreds to thousands of pages), we compare every vector directly against the candidate pages and need no ANN index or MUVERA.
- **Highlighting:** run the layout detector only on the retrieved page to get image and chart boxes. Pick the box with the highest late-interaction patch similarity. If there's no figure box, fall back to a thresholded similarity map. Raw maps are only moderately accurate: about 60% hits at IoU 0.5 for a 4B model **(unverified preprint)**. So we use them to choose a box, never to draw one.
- **Watch list:** NanoVDR-S (69M text-only query encoder, but a 2B teacher model is needed at indexing time); ColNanoVDR (149M, seen only in an abstract).
- **Rejected:** ColPali and ColQwen (3B+); jina-embeddings-v4 and nomic-multimodal (non-commercial or research-only terms).

---

## 5. Windows platform

- **Enumerating all files:** reading the NTFS MFT and USN change journal needs admin rights. Everything gets around this with a background service. Rust crates `ntfs-reader` and `usn-journal-rs` can do the reading. **MVP:** `os.scandir` + `watchdog` over user folders, with no admin rights. **Later:** an MFT/USN service in Rust.
- **PDF library:** **pypdfium2** (Apache-2.0/BSD) for rendering, text, and character boxes. We avoid PyMuPDF because it is AGPL unless you buy a commercial license. pypdfium2 word-box and image-position APIs still need checking in Phase 1.
- **Inference:** ONNX Runtime on CPU by default. Windows ML is Microsoft's current path for GPU and NPU. DirectML is in sustained engineering (no new features) but still supported. Vendor providers (OpenVINO, QNN) are downloaded at runtime.
- **OCR alternative:** Windows.Media.Ocr through `winocr`. It may require package identity **(unverified)**; we benchmark it against RapidOCR.

---

## 6. Storage and search engines

| Need | Pick | Notes |
|---|---|---|
| Metadata and keyword search | **SQLite FTS5** | One file; transactional; incremental with automerge. BM25 is built in with fixed parameters (k1 1.2, b 0.75). Index takes ~8–45% of text size depending on the `detail` setting. |
| Dense vectors | **usearch** (HNSW, int8/f16) | Fast and embeddable. Windows wheel availability is to be confirmed. |
| Visual multi-vectors | numpy blobs per PDF + brute-force MaxSim over candidates | No ANN index needed at this scale |
| Fusion | Our own RRF (~10 lines) | Avoids a heavier dependency |

**Alternatives:**
- **LanceDB:** built-in hybrid search with RRF. Worth it if we want a single engine.
- **sqlite-vec:** tiny and has a Windows wheel, but it is pre-1.0 and brute-force only.
- **tantivy-py:** if FTS5 ranking or speed falls short.

---

## 7. App shell

- **Tauri v2** with its official global-shortcut plugin, plus a **Python sidecar** (PyInstaller; one report cites ~71 MB). Installers are much smaller than Electron's.
- Later, the Rust side of Tauri can host the MFT/USN reader directly.
- For comparison, Flow Launcher is C#/.NET/WPF and PowerToys is moving to WinUI 3. Both are Windows-only stacks; Tauri keeps a Mac or Linux port possible.

---

## 8. Phase 0 benchmark: what we measure before committing

1. Recall@5 and MRR on 30+ queries across 3 large PDFs (text, diagram, and scanned-page queries).
2. Query latency end to end on the target laptop (p50, p95). Target: p95 under 200 ms.
3. Indexing throughput: bge-small chunks/s; ColModernVBERT pages/s; RapidOCR pages/s.
4. Reranker: batched int8 latency for 10, 20, and 30 pairs.
5. Highlighting: hit rate of the chosen box against hand-labelled figure boxes.
6. Index size per 1,000 pages for each tier.

### First measurements (2026-12-16)

**Setup:**
- **Laptop:** i5-12500H (12 cores / 16 threads), 16 GB RAM, on AC power.
- **Corpus:** synthetic, 1,000 pages of ~380 words each, about 3,000 chunks.
- **Caveat:** a game was running in the background and using about 3 cores. Treat every number as pessimistic and noisy, and re-measure on an idle machine with the real corpus.

| What | Result | Notes |
|---|---|---|
| ONNX threads for small models | **4 is best** | Default (16 threads) is 2–4× slower: syncing threads across the CPU's fast and slow cores dominates |
| Query embedding (bge-small int8, 17 tokens) | **16 ms** isolated, up to 90 ms under load | Fine for the budget |
| Indexing throughput (bge-small int8, 160-word chunks) | **~10 chunks/s** (~3 pages/s) | About the CPU's physical limit for this model size. An 800-page book takes ~4 min, which confirms that tiered and lazy indexing is necessary. |
| Keyword + filename + vector lookup | **~8 ms** total | SQLite FTS5 and usearch are not the bottleneck |
| Full search without model time | 93 → **37 ms** | Snippets were the bottleneck; fixed with a sliding window |
| Rerank top 20 (jina-tiny int8, 4 threads) | **~270 ms** | Over budget on its own, so reranking is **off by default** |
| Rerank top 10 | ~120–500 ms | Revisit with the benchmark: rerank only when the top scores are close |

**Next measurements need real data:** recall@5 on the benchmark set once Person C's PDF reader and queries land, and timings on an idle machine.

---

## 9. Reuse check (2026-12-14)

### CollegeKnowledgeBase ([repo](https://github.com/ShauryaKesarwani/CollegeKnowledgeBase))

**What it is:** a cloud RAG chatbot.
- Flask + Next.js.
- Gemini embeddings and Gemini answers.
- Fixed 500-word chunks per page, searched with FAISS by brute force.
- Embeds at about 1.4 chunks per second because of API rate limits.
- No OCR (it skips scanned pages and logs "OCR needed"), no keyword search, no diagrams.

**License:** none. That means all rights are reserved, so we can't copy its code without the authors' permission.

| Item | Use it? | How |
|---|---|---|
| **Its course files** (353 real FY Sem-1 PDFs, PPTX, DOCX, JPGs, some scanned) | **Yes, as test data** | A ready-made, realistic Phase 0 corpus for student users. Use it locally only and never commit it to our repo, because the files are the college's and the authors' copyrighted material. |
| Pages it marks "OCR needed" | **Yes** | Ready-made test cases for our scanned-page and visual tier |
| Code (chunker, ingest, retriever) | **No** | No license, and the design is the opposite of ours (cloud, slow, no keyword search) |
| Ideas: one record per page with `doc_name` / `page` / `path`; resumable indexing; save the index to a temp file then rename it, so a crash can't corrupt it | **Yes, rewritten ourselves** | Standard patterns, not their code |
| PDF viewer (react-pdf → pdf.js, jumps to the page) | **Use pdf.js directly** | pdf.js is Apache-2.0. Its text layer lets us draw highlights in our Tauri UI. |

### ripgrep ([repo](https://github.com/BurntSushi/ripgrep), Unlicense/MIT, ~71k stars)

**What it is:** the fastest *no-index* text search. Every query reads the files again. It's great for code and text, but it can't read PDFs (their text is compressed) and doesn't understand meaning.

| Piece | Use it? | How |
|---|---|---|
| **`ignore` crate** (parallel directory walker with skip rules) | **Yes** | Tier 0 file scan on the Rust side of Tauri, as the non-admin fallback before the MFT reader exists |
| **`rg.exe` as a fallback** | **Yes, small** | Exact-phrase search over plain-text and code files that aren't indexed yet; call it with `--json` |
| `grep-searcher` / `grep-regex` crates | Later, maybe | Literal and regex filtering inside our own Rust code |
| ripgrep for PDFs or meaning-based search | **No** | It can't do either |
| ripgrep-all (`rga`, adds PDF and Office support) | **No** | AGPL license, and it runs external tools on every query, which is too slow for instant results |

## Sources

**Competitors:**
[Windows Central: semantic indexing](https://www.windowscentral.com/software-apps/windows-11/how-to-get-started-with-semantic-indexing-on-windows-11) ·
[Microsoft: improved search](https://www.microsoft.com/en-us/windows/learning-center/find-files-fast-with-improved-search) ·
[The Register](https://www.theregister.com/2025/01/20/microsoft_unveils_windows_search_improvements/) ·
[Fenn (Product Hunt)](https://www.producthunt.com/products/fenn) ·
[Fenn Raycast extension](https://www.raycast.com/thoddnn/fenn-search) ·
[Ferret](https://github.com/Atattia/ferret) ·
[Kensaku](https://alternativeto.net/software/kensaku/about/) ·
[DeskSearch](https://pypi.org/project/desksearch/) ·
[Dotient](https://www.producthunt.com/products/dotient)

**Text models:**
[bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) ·
[arctic-embed-s](https://huggingface.co/Snowflake/snowflake-arctic-embed-s) ·
[EmbeddingGemma](https://huggingface.co/google/embeddinggemma-300m) ·
[nomic-v2-moe](https://huggingface.co/nomic-ai/nomic-embed-text-v2-moe) ·
[bekko blog](https://huggingface.co/blog/hotchpotch/bekko-embedding) ·
[bekko-a25m](https://huggingface.co/hotchpotch/bekko-embedding-v1-a25m) ·
[potion-base-8M](https://huggingface.co/minishlab/potion-base-8M) ·
[jina-reranker-v1-tiny](https://huggingface.co/jinaai/jina-reranker-v1-tiny-en) ·
[MiniLM-L6 reranker](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) ·
[mxbai-rerank-xsmall](https://huggingface.co/mixedbread-ai/mxbai-rerank-xsmall-v1) ·
[bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3) ·
[tiebreak reranker timings](https://raw.githubusercontent.com/zaidwhy/tiebreak/main/README.md)

**Visual:**
[ColPali](https://arxiv.org/abs/2407.01449) ·
[ModernVBERT](https://arxiv.org/html/2510.01149v3) ·
[ColSmol-256M](https://huggingface.co/vidore/colSmol-256M) ·
[colSmol ONNX timing](https://huggingface.co/guyettinger/colSmol-256M-dynamic-onnx) ·
[jina-embeddings-v4](https://arxiv.org/html/2506.18902v3) ·
[nomic-multimodal-3b](https://huggingface.co/nomic-ai/nomic-embed-multimodal-3b) ·
[NanoVDR](https://arxiv.org/abs/2603.12824) ·
[ColNanoVDR](https://arxiv.org/pdf/2609.34899) ·
[Token pooling](https://arxiv.org/abs/2409.14683) ·
[MUVERA](https://arxiv.org/abs/2405.19504) ·
[Qdrant MUVERA bench](https://qdrant.tech/articles/muvera-embeddings/) ·
[Similarity-map grounding](https://arxiv.org/abs/2512.02660v3) ·
[PP-DocLayout](https://arxiv.org/html/2503.17213v1) ·
[DocLayout-YOLO](https://arxiv.org/html/2410.12628v1) ·
[MobileCLIP2](https://arxiv.org/html/2508.20691v1) ·
[ColModernVBERT listing](https://mixpeek.com/model/ModernVBERT/ColModernVBERT.md)

**Platform:**
[Everything service](https://www.voidtools.com/support/everything/everything_service) ·
[ntfs-reader](https://docs.rs/crate/ntfs-reader/latest/source/README.md) ·
[usn-journal-rs](https://docs.rs/usn-journal-rs) ·
[RapidOCR](https://github.com/RapidAI/RapidOCR) ·
[winocr](https://pypi.org/project/winocr) ·
[Windows.Media.Ocr](https://learn.microsoft.com/uwp/api/windows.media.ocr) ·
[PyMuPDF license](https://pymupdf.readthedocs.io/en/latest/about.html) ·
[Windows ML execution providers](https://learn.microsoft.com/en-in/windows/ai/new-windows-ml/supported-execution-providers) ·
[WindowsML repo](https://github.com/microsoft/WindowsML)

**Storage and shell:**
[SQLite FTS5](https://sqlite.org/fts5.html) ·
[tantivy-py](https://pypi.org/project/tantivy/) ·
[sqlite-vec](https://github.com/asg017/sqlite-vec) ·
[usearch benchmarks](https://docs.rs/crate/usearch/2.1.2/source/docs/benchmarks.md) ·
[LanceDB hybrid search](https://docs.lancedb.com/search/hybrid-search) ·
[Embedding quantization](https://sbert.net/examples/applications/embedding-quantization) ·
[Tauri global shortcut](https://v2.tauri.app/plugin/global-shortcut/) ·
[Tauri sidecar issue](https://github.com/tauri-apps/tauri/issues/15134) ·
[Flow Launcher](https://github.com/Flow-Launcher/Flow.Launcher)
