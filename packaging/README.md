# Packaging the engine

`engine.spec` freezes the Python engine into a folder with PyInstaller, so users need no Python.

```
uv run python scripts/build_engine.py        # writes packaging/dist/instafind-engine/
packaging/dist/instafind-engine/instafind-engine --port 8765 --data-dir <dir> --models-dir <dir>
```

PyInstaller cannot cross-compile, so build on the platform you are packaging for, or let GitHub
Actions do it (below).

## First measurements (macOS arm64, Python 3.13, 2026-12-17)

| | |
|---|---|
| Frozen engine folder | **126 MB** (120 MiB) (`onnxruntime` is 75 MB of it; `tokenizers` 9, `numpy` 7, Python 12) |
| Models (not in the folder) | bge-small-en-v1.5 int8 about 34 MB, plus the reranker if shipped |
| Start to ready | 1 to 2 s (the very first launch after a build is slower, probably macOS checking the new files) |
| Memory after start | 45 MB with `--mock`, 150 MB with the real index and model |
| Search results | same as running from source; 3 to 4 ms for a query |

One-folder mode is used on purpose. One-file mode unpacks to a temp folder on every launch, which is
slower and tends to trigger antivirus scans on Windows.

## What is not decided or tested

- An installer signature: Windows warns about an unknown publisher, and macOS blocks the app at first.
- The Mac app on a real Mac since OCR and the glass were added.
- Laptops other than GitHub's Windows machine, and real document collections.

## How the app runs the engine

`app/src-tauri/src/engine.rs` starts the engine when the app launches:

- Release build: runs `<resources>/engine/instafind-engine`. Bundle it with
  `pnpm tauri build --config src-tauri/tauri.bundle.conf.json` after `scripts/build_engine.py` and
  `scripts/fetch_models.py bge-small-en-v1.5`. The config puts the engine in `Resources/engine` and the
  model in `Resources/models`.
- `tauri dev`: starts nothing; run `python -m engine.api` yourself on 8765. To try the real start-up
  path, set `INSTAFIND_ENGINE=<path to built engine>` (and `INSTAFIND_MODELS=<models dir>`).
- Port: the engine gets `--port 0`, prints the port it got, and the shell passes it to the webview
  (`engine_state` command and `engine-state` event).
- Data: `<app data dir>/` (index), models from `<resources>/models` if present, else `<app data dir>/models`.
- Shutdown: the shell kills the engine on exit. It also holds the engine's stdin open and the engine
  quits when that closes, so a crashed app does not leave an engine behind.
- Logs: `<app log dir>/engine.log` (macOS: `~/Library/Logs/dev.instafind.app/`) holds the engine's
  output plus start/exit lines; it rotates to `engine.log.1` past 1 MB. If the engine dies the bar
  says so and Enter restarts it.

Checked on macOS: start on a random port, search works, kill -9 of the engine shows up in the log
and the state, and kill -9 of the app takes the engine down. Also checked on macOS: a real release
build (`InstaFind.app`, 160 MB: engine 120, model 33) starts its bundled engine with the bundled model
and stops it on quit. The Windows build checks the same with the installed app. Not checked: the restart
button in the UI.

## Builds in CI

| Workflow | Runs on | Artifact | Triggers |
|---|---|---|---|
| `windows-build.yml` | `windows-latest` | `instafind-windows` (NSIS installer) | manual, `v*` tags (through `release.yml`), PRs |
| `mac-build.yml` | `macos-15` | `instafind-mac` (disk image) | manual, `v*` tags (through `release.yml`), PRs |

PRs only trigger them when they touch packaging, the Tauri shell or the engine. Both use the steps in
`.github/actions/build-app`: fetch the model, build the engine, smoke-test it (`scripts/smoke_engine.py`:
index, search, thumbnail, OCR), build the installer, check its size, install and use it
(`scripts/smoke_install.py`), upload it. The Windows build takes about 11 minutes.

To release, set `version` in `app/src-tauri/tauri.conf.json`, then push the matching tag (`v0.1.0` for
`0.1.0`; the build fails if they differ). `release.yml` publishes the tested installers as
`InstaFind-Setup.exe` and `InstaFind.dmg`, so these links are always the newest:
<https://github.com/HarshadS7/InstaFind/releases/latest/download/InstaFind-Setup.exe> and
<https://github.com/HarshadS7/InstaFind/releases/latest/download/InstaFind.dmg>.

## The Mac build

It needs **Apple silicon and macOS 15**: `onnxruntime` has no Intel build and OpenCV asks for macOS 15.
`minimumSystemVersion` in `app/src-tauri/tauri.bundle.conf.json` has to follow the locked wheels.

It is released without an Apple Developer ID signature. It is only signed "ad
hoc" (`signingIdentity: "-"`), so macOS blocks a downloaded copy until the user allows it: open it
once, then choose **Open Anyway** under System Settings, Privacy & Security.

The hardened runtime is off. Apple requires it for notarization; turning it on also takes the
`com.apple.security.automation.apple-events` entitlement, or opening PDFs at a page stops working.

What differs from Windows: a plain window instead of the glass, and no battery or idle detection, so
indexing always runs as if plugged in.

## Size budget

`docs/plan.md` §2 sets **installer < 200 MB**. First Windows CI run (2026-12-17): installer **55 MB**,
engine folder 132 MB on disk, plus the 33 MB model inside the installer. The installer compresses
the engine to well under half, so we are far inside the budget today.

What dominates the engine folder is `onnxruntime` (about 60%), then `tokenizers` (9 MB) and `numpy`
(7 MB). None of that can be dropped: they are the search path. The cheap trims left are a few MB
(`numpy.random`, `onnxruntime` tools) and are not worth the risk of a broken import. Heavier options
(Nuitka, a custom onnxruntime build with fewer operators) are not justified at this margin.

So the work is to **notice growth**, not to shrink now:
- `scripts/build_engine.py` prints the largest folders after each build.
- The Windows workflow prints the installer and engine sizes in the run summary, warns above 150 MB
  and fails above 200 MB.

With the readers and OCR in (Windows, 2026-12-26) the engine folder is **264 MB** on disk, about 94 MB
compressed with xz. OpenCV (90 MB) and the OCR models (32 MB) are the additions. The
installer is **109 MB** (CI, 2026-12-27). `engine.spec` drops OpenCV's
video decoder and a second copy of NumPy's maths library, 50 MB together.
