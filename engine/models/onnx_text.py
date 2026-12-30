"""Sentence embedder running on ONNX Runtime (default: bge-small-en-v1.5)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np

from engine.models.base import l2_normalize
from engine.models.runtime import CPU, DEFAULT_THREADS, load_tokenizer, make_session

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class OnnxTextEmbedder:
    """Expects `model_dir` to hold `tokenizer.json` and an ONNX export (see `runtime`). Uses its
    `sentence_embedding` output if it has one, else the CLS token. Only the first `dim` numbers
    of each vector are kept: the model is trained so that they carry most of the meaning, and
    shorter vectors are quicker to search."""

    def __init__(
        self,
        model_dir: str | Path,
        *,
        query_prefix: str = QUERY_PREFIX,
        dim: int = 384,
        max_length: int = 512,
        batch_size: int = 32,
        threads: int = DEFAULT_THREADS,
        providers: Sequence[str] = CPU,
    ) -> None:
        model_dir = Path(model_dir)
        self.session = make_session(model_dir, threads=threads, providers=providers)
        self.tokenizer = load_tokenizer(model_dir, max_length)
        self._input_names = {i.name for i in self.session.get_inputs()}
        self.query_prefix = query_prefix
        self.batch_size = batch_size
        self.dim = dim

    def embed_queries(self, texts: Sequence[str]) -> np.ndarray:
        return self._embed([self.query_prefix + t for t in texts])

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        return self._embed(list(texts))

    def _embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        out = [
            self._embed_batch(texts[i : i + self.batch_size])
            for i in range(0, len(texts), self.batch_size)
        ]
        return np.concatenate(out)

    def _embed_batch(self, texts: list[str]) -> np.ndarray:
        encodings = self.tokenizer.encode_batch(texts)
        ids = np.array([e.ids for e in encodings], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)
        feeds = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self._input_names:
            feeds["token_type_ids"] = np.zeros_like(ids)
        if any(o.name == "sentence_embedding" for o in self.session.get_outputs()):
            (vectors,) = self.session.run(["sentence_embedding"], feeds)
        else:  # BGE exports give one vector per token; the first (CLS) stands for the text
            vectors = self.session.run(None, feeds)[0][:, 0]
        return l2_normalize(vectors[:, : self.dim])
