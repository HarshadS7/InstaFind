<h1><img src="site/mark.svg" alt="" width="32" height="32"> InstaFind</h1>

**Offline search for your documents, on Windows and Mac.** Press a hotkey, type what you remember,
press Enter: InstaFind opens the right file at the right page, with the matching words or figure
highlighted.

[Download for Windows](https://github.com/HarshadS7/InstaFind/releases/latest/download/InstaFind-Setup.exe) ·
[Download for Mac](https://github.com/HarshadS7/InstaFind/releases/latest/download/InstaFind.dmg)

<!-- Demo video goes here -->

![Search results for "why processes wait for each other forever"](docs/images/search.png)

## What it does

- Finds pages by **meaning and keywords**: "why processes wait for each other forever" and
  "Theorem 4.2" both work.
- Reads PDF, DOCX, PPTX, TXT and Markdown, plus **scanned pages and images** (OCR).
- Ask for a **diagram or figure** and it draws a box around it.
- Opens PDFs in its own viewer at the right page.
- Indexes in the background and follows changes to your files.
- Runs entirely on your computer. Nothing you index is uploaded.

![A PDF open at the matching page, with the words highlighted](docs/images/viewer.png)

<sub>Sample page from <a href="https://greenteapress.com/wp/semaphores/">The Little Book of Semaphores</a> by Allen B. Downey.</sub>

## Get started

1. Install and open InstaFind.
2. Choose the folders to search.
3. Press **Alt+Shift+Space** (**Option+Shift+Space** on a Mac) and type what you remember. You can
   change the shortcut in Settings.

**Mac:** you need Apple silicon and macOS 15 or later. The app is not signed with an Apple Developer
ID, so macOS blocks it at first: open it once, then choose **Open Anyway** under System Settings,
Privacy & Security.

| You want | Type |
|---|---|
| A page by its content | `why processes wait for each other forever` |
| An exact term | `Theorem 4.2` |
| A figure | `diagram of a resource graph` |
| A file by name | `laser formulas` |

## Limits

- English only.
- Photos are found by the text in them, not by what they show.
- Scanned pages take a few seconds each to index.

## Documentation

| Read | For |
|---|---|
| [User guide](docs/user-guide.md) | Using the app |
| [Architecture](docs/architecture.md) | How the engine and app work |
| [Project plan](docs/plan.md) | Scope, contracts, current status |
| [Benchmark](bench/README.md) | Measuring search quality and speed |
| [Packaging](packaging/README.md) | Building the installer |

## Develop

You need [uv](https://docs.astral.sh/uv/), Node 22 with pnpm, and Rust. On Windows, Rust
also needs the Visual Studio Build Tools with the "Desktop development with C++" workload.

```
uv sync
uv run python scripts/fetch_models.py bge-small-en-v1.5    # about 34 MB, once
uv run python -m engine.api              # engine on http://127.0.0.1:8765

cd app
pnpm install
pnpm tauri dev
```

Add `--mock` to the engine command to work on the app with canned results and no models.

## Check your changes

```
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run python scripts/smoke_engine.py    # the real engine on real files, including OCR
uv run python -m bench.sample && uv run python -m bench.run
cd app && pnpm build
```
