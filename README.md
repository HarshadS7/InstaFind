# InstaFind

Offline search for Windows. Press a hotkey, type what you remember, press Enter: InstaFind opens the
right file at the right page, with the matching words or figure highlighted.

- Finds pages by **meaning and keywords**: "four conditions needed for deadlock" and "Theorem 4.2"
  both work.
- Reads PDF, DOCX, PPTX, TXT and Markdown, plus **scanned pages and images** (OCR).
- Ask for a **diagram or figure** and it draws a box around it.
- Indexes in the background and follows changes to your files.
- Runs entirely on your computer. Nothing is uploaded.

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
uv run python scripts/fetch_models.py    # about 70 MB, once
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
