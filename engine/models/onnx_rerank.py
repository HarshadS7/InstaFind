"""Cross-encoder reranker on ONNX Runtime (default: jina-reranker-v1-tiny-en)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np

from engine.models.runtime import CPU, DEFAULT_THREADS, load_tokenizer, make_session


class OnnxReranker:
    """Expects `model_dir` to hold an ONNX cross-encoder and its `tokenizer.json`."""

    def __init__(
        self,
        model_dir: str | Path,
        *,
        max_length: int = 256,
        threads: int = DEFAULT_THREADS,
        providers: Sequence[str] = CPU,
    ) -> None:
        model_dir = Path(model_dir)
        self.session = make_session(model_dir, threads=threads, providers=providers)
        self.tokenizer = load_tokenizer(model_dir, max_length)
        self._input_names = {i.name for i in self.session.get_inputs()}

    def score(self, query: str, passages: Sequence[str]) -> np.ndarray:
        if not passages:
            return np.zeros(0, dtype=np.float32)
        encodings = self.tokenizer.encode_batch([(query, p) for p in passages])
        feeds = {
            "input_ids": np.array([e.ids for e in encodings], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in encodings], dtype=np.int64),
        }
        if "token_type_ids" in self._input_names:
            feeds["token_type_ids"] = np.array([e.type_ids for e in encodings], dtype=np.int64)
        logits = self.session.run(None, feeds)[0]
        return np.asarray(logits, dtype=np.float32).reshape(len(passages), -1)[:, 0]
