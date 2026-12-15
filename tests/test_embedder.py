import os
from pathlib import Path

import numpy as np
import pytest

from engine.models.base import l2_normalize
from engine.models.onnx_text import OnnxTextEmbedder, pool

MODEL_DIR = Path(os.environ.get("INSTAFIND_TEXT_MODEL", "models/bge-small-en-v1.5"))


def test_pool_cls_takes_first_token():
    hidden = np.arange(12, dtype=np.float32).reshape(1, 3, 4)
    assert pool(hidden, np.ones((1, 3)), "cls").tolist() == [[0, 1, 2, 3]]


def test_pool_mean_ignores_padding():
    hidden = np.array([[[2.0, 2.0], [4.0, 4.0], [100.0, 100.0]]])
    mask = np.array([[1, 1, 0]])
    assert pool(hidden, mask, "mean").tolist() == [[3.0, 3.0]]


def test_l2_normalize_unit_length_and_zero_safe():
    out = l2_normalize(np.array([[3.0, 4.0], [0.0, 0.0]]))
    assert np.allclose(out[0], [0.6, 0.8]) and np.allclose(out[1], [0.0, 0.0])


def test_missing_model_dir_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        OnnxTextEmbedder(tmp_path)


@pytest.mark.skipif(not MODEL_DIR.exists(), reason="text model not downloaded")
def test_real_model_ranks_related_text_higher():
    emb = OnnxTextEmbedder(MODEL_DIR)
    q = emb.embed_queries(["two processes waiting on each other forever"])[0]
    docs = emb.embed_documents(
        [
            "Deadlock occurs when processes hold resources and wait for each other.",
            "Photosynthesis converts light into chemical energy.",
        ]
    )
    assert docs.shape == (2, emb.dim)
    assert docs[0] @ q > docs[1] @ q
