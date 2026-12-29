import numpy as np

from engine.store.vectors import VectorIndex


def _unit(v):
    v = np.asarray(v, dtype=np.float32)
    return v / np.linalg.norm(v)


def test_search_returns_nearest_first():
    index = VectorIndex(dim=3)
    index.add([10, 20, 30], np.stack([_unit([1, 0, 0]), _unit([0, 1, 0]), _unit([1, 1, 0])]))
    hits = index.search(_unit([1, 0.1, 0]), k=2)
    assert [key for key, _ in hits] == [10, 30]
    assert hits[0][1] > hits[1][1]


def test_remove_and_empty_search():
    index = VectorIndex(dim=2)
    assert index.search(_unit([1, 0]), k=5) == []
    index.add([1, 2], np.stack([_unit([1, 0]), _unit([0, 1])]))
    index.remove([1])
    assert [key for key, _ in index.search(_unit([1, 0]), k=5)] == [2]


def test_save_and_reload(tmp_path):
    path = tmp_path / "chunks.usearch"
    index = VectorIndex(dim=2, path=path)
    index.add([7], _unit([1, 1])[None, :])
    index.save()
    assert [key for key, _ in VectorIndex(dim=2, path=path).search(_unit([1, 1]), k=1)] == [7]


def test_similarity_survives_int8_storage():
    vectors = np.random.default_rng(0).normal(size=(200, 384))
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    index = VectorIndex(dim=384)
    index.add(range(200), vectors)
    query = vectors[0] + vectors[1]
    query /= np.linalg.norm(query)
    for hits in (index.search(query, k=5), index.search_among(query, range(200), k=5)):
        assert all(abs(score - vectors[key] @ query) < 0.005 for key, score in hits)
