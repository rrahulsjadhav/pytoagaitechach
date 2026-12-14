import pickle
from types import SimpleNamespace

import numpy as np
import pytest
from day11_embed_compare import (
    EMBEDDING_TEXTS,
    MODEL,
    PickleEmbeddingStore,
    embed_texts,
    nearest_neighbor_indices,
    normalize_embeddings,
    print_comparison,
    similarity_matrix,
)


def test_normalized_similarity_is_cosine_and_ignores_self() -> None:
    vectors = np.asarray([[3.0, 0.0], [1.0, 1.0], [0.0, 4.0]], dtype=np.float32)

    similarities = similarity_matrix(vectors, normalize=True)
    neighbors = nearest_neighbor_indices(similarities)

    assert similarities[0, 0] == pytest.approx(1.0)
    assert similarities[0, 1] == pytest.approx(1 / np.sqrt(2))
    assert neighbors.tolist() == [1, 0, 1]


def test_normalization_rejects_zero_vectors() -> None:
    with pytest.raises(ValueError, match="zero-length"):
        normalize_embeddings(np.asarray([[0.0, 0.0]], dtype=np.float32))


def test_pickle_store_saves_loads_and_unloads(tmp_path) -> None:
    path = tmp_path / "vectors.pkl"
    store = PickleEmbeddingStore(path)
    texts = ["first", "second"]
    vectors = np.asarray([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)

    store.save(MODEL, texts, vectors)
    assert path.is_file()
    assert not store.loaded

    loaded = store.load()
    assert store.loaded
    assert loaded["model"] == MODEL
    assert loaded["texts"] == texts
    np.testing.assert_array_equal(loaded["vectors"], vectors)

    store.unload()
    assert not store.loaded
    with pytest.raises(RuntimeError, match="No embedding artifact"):
        _ = store.data


def test_pickle_store_rejects_unsupported_format(tmp_path) -> None:
    path = tmp_path / "vectors.pkl"
    path.write_bytes(pickle.dumps({"format_version": 99}))

    with pytest.raises(ValueError, match="format version"):
        PickleEmbeddingStore(path).load()


def test_embed_texts_orders_vectors_by_input_index() -> None:
    response = SimpleNamespace(
        data=[
            SimpleNamespace(index=1, embedding=[0.0, 1.0]),
            SimpleNamespace(index=0, embedding=[1.0, 0.0]),
        ],
        usage=SimpleNamespace(prompt_tokens=7),
    )
    client = SimpleNamespace(
        embeddings=SimpleNamespace(create=lambda **kwargs: response)
    )

    vectors, input_tokens = embed_texts(client, ["first", "second"])

    np.testing.assert_array_equal(vectors, [[1.0, 0.0], [0.0, 1.0]])
    assert input_tokens == 7


def test_comparison_excludes_negation_pair_from_ticket_neighbors(capsys) -> None:
    vectors = np.eye(len(EMBEDDING_TEXTS), dtype=np.float32)
    vectors[10] = vectors[0]
    artifact = {"model": MODEL, "texts": EMBEDDING_TEXTS, "vectors": vectors}

    print_comparison(artifact)

    output = capsys.readouterr().out
    first_neighbor_line = next(
        line for line in output.splitlines() if line.startswith(TICKET_TITLE_PREFIX)
    )
    assert "Remote access tunnel keeps failing" in first_neighbor_line
    assert "VPN works" not in first_neighbor_line


TICKET_TITLE_PREFIX = "VPN keeps disconnecting at home"
