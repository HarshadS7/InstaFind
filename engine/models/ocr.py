"""Text recognition with RapidOCR (PP-OCR models on ONNX Runtime). The models ship inside the
rapidocr package, so nothing is downloaded."""

from __future__ import annotations

import numpy as np
from PIL import Image

from engine.contracts import Word
from engine.geometry import union
from engine.models.runtime import DEFAULT_THREADS

# Text is located on a smaller copy and read at full size. Locating it at full size takes twice
# as long per page and found no extra words on a typical scan.
_DETECT_SIDE = 960


class RapidOcr:
    """Loads its models on first use, because most sessions never need them."""

    def __init__(self, threads: int = DEFAULT_THREADS) -> None:
        self._threads = threads
        self._engine = None

    def read(self, image: Image.Image) -> tuple[str, tuple[Word, ...]]:
        """The text, one line per text line, and its words with boxes in pixels."""
        pixels = np.asarray(image.convert("RGB"))[:, :, ::-1]  # RapidOCR expects BGR
        found = self._load()(pixels, return_word_box=True)
        if not found.txts:
            return "", ()
        words = tuple(
            Word(text, union((x, y, x, y) for x, y in corners))
            for line in found.word_results
            for text, _score, corners in line
            if text.strip()
        )
        return "\n".join(found.txts), words

    def close(self) -> None:
        """Free the models (a few hundred MB) until the next page to read."""
        self._engine = None

    def _load(self):
        if self._engine is None:
            from rapidocr import RapidOCR  # heavy import

            self._engine = RapidOCR(
                params={
                    "Global.log_level": "error",
                    "Global.use_cls": False,  # upside-down lines; rare, and costs time
                    "Det.limit_type": "max",
                    "Det.limit_side_len": _DETECT_SIDE,
                    "EngineConfig.onnxruntime.intra_op_num_threads": self._threads,
                    "EngineConfig.onnxruntime.inter_op_num_threads": 1,
                }
            )
        return self._engine
