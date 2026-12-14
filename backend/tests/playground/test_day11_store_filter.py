from pathlib import Path

import chromadb
import numpy as np
import pytest
from day11_store_filter import (
    Chunk,
    create_collections,
    index_chunks,
    load_chunks,
    search,
)


def test_load_chunks_preserves_section_and_filter_metadata() -> None:
    chunks = load_chunks()

    assert chunks
    vpn_chunks = [chunk for chunk in chunks if chunk.metadata["team"] == "network"]
    identity_chunks = [
        chunk for chunk in chunks if chunk.metadata["team"] == "identity"
    ]
    assert vpn_chunks
    assert identity_chunks
    assert any("Vpn Setup >" in chunk.text for chunk in vpn_chunks)
    assert all(chunk.metadata["status"] == "published" for chunk in chunks)


def test_chunk_markdown_rejects_invalid_overlap(tmp_path: Path) -> None:
    from day11_store_filter import chunk_markdown

    with pytest.raises(ValueError, match="overlap"):
        chunk_markdown(tmp_path / "unused.md", size=10, overlap=10)


def test_chroma_metric_collections_upsert_and_filter(tmp_path: Path) -> None:
    client = chromadb.EphemeralClient()
    cosine, l2 = create_collections(client)
    chunks = [
        Chunk("network:1", "vpn instructions", {"team": "network", "exercise": "day11_try3"}),
        Chunk("identity:1", "password instructions", {"team": "identity", "exercise": "day11_try3"}),
    ]
    vectors = np.asarray([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)

    index_chunks(cosine, chunks, vectors)
    index_chunks(cosine, chunks, vectors)
    index_chunks(l2, chunks, vectors)

    assert cosine.count() == 2
    assert l2.count() == 2
    assert cosine.metadata["hnsw:space"] == "cosine"
    assert (l2.metadata or {}).get("hnsw:space", "l2") == "l2"
    assert [hit.id for hit in search(cosine, vectors[0], k=2, team="network")] == [
        "network:1"
    ]


def test_filter_before_top_k_keeps_eligible_results() -> None:
    client = chromadb.EphemeralClient()
    collection = client.get_or_create_collection(
        "filter_order",
        metadata={"hnsw:space": "cosine"},
    )
    chunks = [
        Chunk("identity:1", "password reset", {"team": "identity", "exercise": "day11_try3"}),
        Chunk("network:1", "network reset", {"team": "network", "exercise": "day11_try3"}),
        Chunk("network:2", "vpn reset", {"team": "network", "exercise": "day11_try3"}),
    ]
    vectors = np.asarray(
        [[1.0, 0.0], [0.8, 0.6], [0.7, 0.714]], dtype=np.float32
    )
    index_chunks(collection, chunks, vectors)
    query = np.asarray([1.0, 0.0], dtype=np.float32)

    before_top_k = search(collection, query, k=1, team="network")
    after_top_k = [
        hit
        for hit in search(collection, query, k=1)
        if hit.metadata["team"] == "network"
    ]

    assert [hit.id for hit in before_top_k] == ["network:1"]
    assert after_top_k == []


def test_search_rejects_invalid_top_k() -> None:
    client = chromadb.EphemeralClient()
    collection = client.get_or_create_collection("empty")

    with pytest.raises(ValueError, match="k must be at least 1"):
        search(collection, np.asarray([1.0, 0.0]), k=0)
