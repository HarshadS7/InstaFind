# Packaging the engine

`engine.spec` freezes the Python engine into a folder with PyInstaller, so users need no Python.

```
uv run python scripts/build_engine.py        # writes packaging/dist/instafind-engine/
packaging/dist/instafind-engine/instafind-engine --port 8765 --data-dir <dir> --models-dir <dir>
```

PyInstaller cannot cross-compile. Build on each target platform (Windows first, so use a Windows
machine or a GitHub Actions `windows-latest` runner).

## First measurements (macOS arm64, Python 3.13, 2026-12-17)

| | |
|---|---|
| Frozen engine folder | **126 MB** (120 MiB) (`onnxruntime` is 75 MB of it; `tokenizers` 9, `numpy` 7, Python 12) |
| Models (not in the folder) | bge-small int8 about 34 MB, plus the reranker if shipped |
| Start to ready | 1 to 2 s (the very first launch after a build is slower, probably macOS checking the new files) |
| Memory after start | 45 MB with `--mock`, 150 MB with the real index and model |
| Search results | same as running from source; 3 to 4 ms for a query |

One-folder mode is used on purpose. One-file mode unpacks to a temp folder on every launch, which is
slower and tends to trigger antivirus scans on Windows.

## What is not decided or tested

- Windows build, the Tauri bundle around it, and a clean-machine install.
- How the app starts the engine and picks a port. The app still expects `127.0.0.1:8765`.
- Size: `onnxruntime` dominates. Options are a smaller build or dropping unused execution providers.
- C's readers add `pypdfium2`, `rapidocr` and others. Re-measure when they land, and add any hidden
  imports to `engine.spec`.
