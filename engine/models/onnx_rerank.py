"""Cross-encoder reranker on ONNX Runtime (default: jina-reranker-v1-tiny-en)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from engine.models.onnx_text import find_model_file


class OnnxReranker:
    """Expects `model_dir` to hold an ONNX cross-encoder and its `tokenizer.json`."""

    def __init__(
        self,
        model_dir: str | Path,
        *,
        max_length: int = 256,
        providers: Sequence[str] = ("CPUExecutionProvider",),
    ) -> None:
        model_dir = Path(model_dir)
        self.tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length)
        self.tokenizer.enable_padding()
        self.session = ort.InferenceSession(str(find_model_file(model_dir)), providers=list(providers))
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
