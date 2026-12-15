"""ONNX Runtime session setup shared by every model."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import onnxruntime as ort
from tokenizers import Tokenizer

# Measured on a 12-core hybrid laptop CPU (i5-12500H): small models run 2-4x faster on
# 4 threads than on all 16, because thread syncing across P- and E-cores dominates.
DEFAULT_THREADS = 4
CPU = ("CPUExecutionProvider",)


def find_model_file(model_dir: Path) -> Path:
    """Prefer the int8 export when both are present."""
    for name in (
        "model_quantized.onnx",
        "model.onnx",
        "onnx/model_quantized.onnx",
        "onnx/model.onnx",
    ):
        if (model_dir / name).exists():
            return model_dir / name
    raise FileNotFoundError(f"No model.onnx or model_quantized.onnx in {model_dir}")


def make_session(
    model_dir: Path, *, threads: int = DEFAULT_THREADS, providers: Sequence[str] = CPU
) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession(str(find_model_file(model_dir)), options, providers=list(providers))


def load_tokenizer(model_dir: Path, max_length: int) -> Tokenizer:
    """Tokenizer that truncates to `max_length` and pads each batch to its longest text."""
    tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
    tokenizer.enable_truncation(max_length)
    tokenizer.enable_padding()
    return tokenizer
