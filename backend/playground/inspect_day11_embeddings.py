"""Inspect a trusted Day 11 embedding pickle without making an API call."""

import argparse
from pathlib import Path
from typing import Any

import numpy as np
from day11_embed_compare import DEFAULT_PICKLE_PATH, PickleEmbeddingStore


def display_artifact(artifact: dict[str, Any], *, full_vectors: bool = False) -> None:
    """Print pickle metadata, texts, and either vector previews or full vectors."""
    texts = artifact["texts"]
    vectors = artifact["vectors"]
    print(f"Model: {artifact['model']}")
    print(f"Format version: {artifact['format_version']}")
    print(f"Vector shape: {vectors.shape}")
    print(f"Vector dtype: {vectors.dtype}")
    print(f"Stored texts: {len(texts)}")

    if full_vectors:
        np.set_printoptions(threshold=np.inf, linewidth=160, precision=6)

    print("\nEmbedding contents:")
    for index, text in enumerate(texts):
        vector = vectors[index]
        norm = float(np.linalg.norm(vector))
        if full_vectors:
            values = np.array2string(vector, separator=", ")
        else:
            preview = ", ".join(f"{value:.6f}" for value in vector[:8])
            suffix = ", ..." if vector.size > 8 else ""
            values = f"[{preview}{suffix}]"
        print(f"{index}: {text!r}")
        print(f"   norm={norm:.6f}  vector={values}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pickle", type=Path, default=DEFAULT_PICKLE_PATH)
    parser.add_argument(
        "--full-vectors",
        action="store_true",
        help="Print every vector value instead of an eight-value preview.",
    )
    args = parser.parse_args(argv)
    if not args.pickle.is_file():
        parser.error(f"Embedding pickle does not exist: {args.pickle}")

    store = PickleEmbeddingStore(args.pickle)
    try:
        display_artifact(store.load(), full_vectors=args.full_vectors)
    finally:
        store.unload()


if __name__ == "__main__":
    main()
