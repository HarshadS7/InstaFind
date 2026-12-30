"""Download the ONNX models the engine uses into ./models (gitignored).

Usage: uv run python scripts/fetch_models.py [name ...]
"""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

HF = "https://huggingface.co/{repo}/resolve/main/{path}"
MODELS_DIR = Path(__file__).resolve().parent.parent / "models"

# name -> (Hugging Face repo, {remote path: local file name})
MODELS: dict[str, tuple[str, dict[str, str]]] = {
    "bge-small-en-v1.5": (
        "Xenova/bge-small-en-v1.5",
        {"onnx/model_quantized.onnx": "model_quantized.onnx", "tokenizer.json": "tokenizer.json"},
    ),
    "mdbr-leaf-ir": (
        "MongoDB/mdbr-leaf-ir",
        {
            "onnx/model_quantized.onnx": "model_quantized.onnx",
            "onnx/model_quantized.onnx_data": "model_quantized.onnx_data",  # the weights
            "tokenizer.json": "tokenizer.json",
        },
    ),
    "jina-reranker-v1-tiny-en": (
        "jinaai/jina-reranker-v1-tiny-en",
        {"onnx/model_quantized.onnx": "model_quantized.onnx", "tokenizer.json": "tokenizer.json"},
    ),
}


def fetch(name: str) -> None:
    repo, files = MODELS[name]
    target = MODELS_DIR / name
    target.mkdir(parents=True, exist_ok=True)
    for remote, local in files.items():
        dest = target / local
        if dest.exists():
            print(f"  have {name}/{local}")
            continue
        tmp = dest.with_suffix(dest.suffix + ".part")
        urllib.request.urlretrieve(HF.format(repo=repo, path=remote), tmp)
        tmp.replace(dest)
        print(f"  got  {name}/{local} ({dest.stat().st_size / 1e6:.1f} MB)")


def main(names: list[str]) -> None:
    unknown = set(names) - MODELS.keys()
    if unknown:
        sys.exit(f"Unknown model(s): {', '.join(sorted(unknown))}. Known: {', '.join(MODELS)}")
    for name in names or MODELS:
        print(name)
        fetch(name)


if __name__ == "__main__":
    main(sys.argv[1:])
