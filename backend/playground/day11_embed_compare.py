"""Day 11 Try it 1: embed ticket titles and compare similarity rankings."""

import argparse
import os
import pickle
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from llm_settings import LLMSettings
from openai import OpenAI

MODEL = "text-embedding-3-small"
TICKET_TITLES = [
    "VPN keeps disconnecting at home",
    "Remote access tunnel keeps failing",
    "Forgot my password",
    "Password reset link expired",
    "Printer prints faded pages",
    "Printer is jammed again",
    "Laptop won't turn on",
    "Need access to the Finance drive",
    "Outlook out-of-office setup",
    "Wi-Fi password for guests",
]
NEGATION_PAIR = ["VPN works", "VPN does not work"]
EMBEDDING_TEXTS = [*TICKET_TITLES, *NEGATION_PAIR]
DEFAULT_PICKLE_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "embeddings"
    / "day11_try1_embeddings.pkl"
)
PICKLE_FORMAT_VERSION = 1


def embed_texts(
    client: OpenAI, texts: list[str], model: str = MODEL
) -> tuple[np.ndarray, int | None]:
    """Request embeddings and return vectors in the same order as the input."""
    if not texts or any(not text.strip() for text in texts):
        raise ValueError("texts must contain non-empty strings")

    response = client.embeddings.create(model=model, input=texts)
    if len(response.data) != len(texts):
        raise RuntimeError(
            f"Embedding service returned {len(response.data)} vectors "
            f"for {len(texts)} inputs."
        )
    ordered_data = sorted(response.data, key=lambda item: item.index)
    if [item.index for item in ordered_data] != list(range(len(texts))):
        raise RuntimeError("Embedding service returned duplicate or missing input indexes.")
    vectors = np.asarray([item.embedding for item in ordered_data], dtype=np.float32)
    if vectors.ndim != 2 or vectors.shape[0] != len(texts):
        raise RuntimeError("Embedding service returned vectors with an invalid shape.")
    if not np.isfinite(vectors).all():
        raise RuntimeError("Embedding service returned non-finite vector values.")
    return vectors, response.usage.prompt_tokens if response.usage is not None else None


def normalize_embeddings(vectors: np.ndarray) -> np.ndarray:
    """Return unit-length vectors so dot product is cosine similarity."""
    values = np.asarray(vectors, dtype=np.float32)
    if values.ndim != 2 or values.shape[0] == 0 or values.shape[1] == 0:
        raise ValueError("vectors must be a non-empty 2D array")
    if not np.isfinite(values).all():
        raise ValueError("vectors must contain only finite values")
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    if np.any(norms == 0):
        raise ValueError("zero-length embeddings cannot be normalized")
    return values / norms


def similarity_matrix(vectors: np.ndarray, *, normalize: bool) -> np.ndarray:
    """Compute pairwise dot products, optionally using cosine similarity."""
    values = normalize_embeddings(vectors) if normalize else np.asarray(vectors)
    if values.ndim != 2 or values.shape[0] == 0:
        raise ValueError("vectors must be a non-empty 2D array")
    if not np.isfinite(values).all():
        raise ValueError("vectors must contain only finite values")
    return values @ values.T


def nearest_neighbor_indices(similarities: np.ndarray) -> np.ndarray:
    """Return each vector's most similar other vector, excluding itself."""
    matrix = np.asarray(similarities)
    if matrix.ndim != 2 or matrix.shape[0] != matrix.shape[1] or matrix.shape[0] < 2:
        raise ValueError("similarities must be a square matrix with at least two rows")
    without_self = matrix.copy()
    np.fill_diagonal(without_self, -np.inf)
    return np.argmax(without_self, axis=1)


class PickleEmbeddingStore:
    """Persist embeddings in a local pickle and manage their in-memory lifetime.

    Only load pickle files created by this exercise. Unpickling untrusted files
    can execute arbitrary code.
    """

    def __init__(self, path: Path = DEFAULT_PICKLE_PATH) -> None:
        self.path = path
        self._data: dict[str, Any] | None = None

    @property
    def loaded(self) -> bool:
        return self._data is not None

    @property
    def data(self) -> dict[str, Any]:
        if self._data is None:
            raise RuntimeError("No embedding artifact is loaded in memory.")
        return self._data

    def save(self, model: str, texts: list[str], vectors: np.ndarray) -> None:
        """Validate and atomically write an embedding artifact."""
        values = np.asarray(vectors, dtype=np.float32)
        if values.ndim != 2 or values.shape[0] != len(texts) or not texts:
            raise ValueError("Each non-empty text list entry needs one embedding vector.")
        if not np.isfinite(values).all():
            raise ValueError("vectors must contain only finite values")
        payload = {
            "format_version": PICKLE_FORMAT_VERSION,
            "model": model,
            "texts": list(texts),
            "vectors": values.tolist(),
        }

        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=self.path.parent, suffix=".tmp", delete=False
            ) as output:
                temporary_path = Path(output.name)
                pickle.dump(payload, output, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(temporary_path, self.path)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()

    def load(self) -> dict[str, Any]:
        """Load and validate this exercise's trusted pickle into memory."""
        with self.path.open("rb") as source:
            payload = pickle.load(source)
        if not isinstance(payload, dict):
            raise TypeError("Embedding pickle must contain a dictionary.")
        if payload.get("format_version") != PICKLE_FORMAT_VERSION:
            raise ValueError("Unsupported embedding pickle format version.")
        if not isinstance(payload.get("model"), str):
            raise TypeError("Embedding pickle is missing a model name.")
        texts = payload.get("texts")
        if not isinstance(texts, list) or not texts or not all(
            isinstance(text, str) and text for text in texts
        ):
            raise ValueError("Embedding pickle contains invalid texts.")
        vectors = np.asarray(payload.get("vectors"), dtype=np.float32)
        if vectors.ndim != 2 or vectors.shape[0] != len(texts) or vectors.shape[1] == 0:
            raise ValueError("Embedding pickle contains vectors with an invalid shape.")
        if not np.isfinite(vectors).all():
            raise ValueError("Embedding pickle contains non-finite vector values.")
        payload["vectors"] = vectors
        self._data = payload
        return self._data

    def unload(self) -> None:
        """Release the loaded vectors and metadata from this store."""
        self._data = None


def print_comparison(artifact: dict[str, Any]) -> None:
    texts = artifact["texts"]
    vectors = artifact["vectors"]
    title_count = len(TICKET_TITLES)
    if texts[:title_count] != TICKET_TITLES or texts[title_count:] != NEGATION_PAIR:
        raise ValueError(
            "The embedding pickle does not contain this exercise's expected inputs."
        )

    ticket_vectors = vectors[:title_count]
    cosine = similarity_matrix(ticket_vectors, normalize=True)
    raw_dot = similarity_matrix(ticket_vectors, normalize=False)
    cosine_neighbors = nearest_neighbor_indices(cosine)
    raw_neighbors = nearest_neighbor_indices(raw_dot)

    print(f"Model: {artifact['model']}")
    print("Normalized cosine similarity matrix (ten ticket titles):")
    print(np.array2string(cosine[:title_count, :title_count], precision=2, suppress_small=True))
    print("\nNearest neighbors:")
    print(f"{'Ticket title':<39} {'Nearest neighbor':<39} {'Cosine':>7}")
    for index, neighbor in enumerate(cosine_neighbors[:title_count]):
        print(
            f"{texts[index][:38]:<39} {texts[neighbor][:38]:<39} "
            f"{cosine[index, neighbor]:>7.3f}"
        )

    same = cosine_neighbors[:title_count] == raw_neighbors[:title_count]
    print(
        "\nUnnormalized dot-product vs normalized cosine: "
        f"{int(np.count_nonzero(same))}/{title_count} nearest-neighbor ranks match."
    )
    works_index = texts.index(NEGATION_PAIR[0])
    not_works_index = texts.index(NEGATION_PAIR[1])
    negation_similarity = similarity_matrix(
        vectors[[works_index, not_works_index]], normalize=True
    )[0, 1]
    print(
        "Negation pair cosine similarity "
        f"({NEGATION_PAIR[0]!r} / {NEGATION_PAIR[1]!r}): "
        f"{negation_similarity:.3f}"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pickle", type=Path, default=DEFAULT_PICKLE_PATH)
    parser.add_argument(
        "--reuse",
        action="store_true",
        help="Load an existing pickle instead of requesting new embeddings.",
    )
    args = parser.parse_args(argv)

    store = PickleEmbeddingStore(args.pickle)
    if args.reuse:
        if not store.path.is_file():
            parser.error(f"Embedding pickle does not exist: {store.path}")
        print(f"Reusing embeddings from {store.path}")
    else:
        settings = LLMSettings()
        client = settings.create_client()
        vectors, input_tokens = embed_texts(client, EMBEDDING_TEXTS, MODEL)
        store.save(MODEL, EMBEDDING_TEXTS, vectors)
        print(
            f"Embedded {len(TICKET_TITLES)} ticket titles and the negation pair "
            f"with {MODEL}; input tokens={input_tokens}."
        )
        print(f"Pickle saved: {store.path}")

    try:
        artifact = store.load()
        print(f"Loaded {len(artifact['texts'])} vectors into memory.")
        print_comparison(artifact)
    finally:
        store.unload()
    print(f"Embedding data unloaded from memory: {not store.loaded}")


if __name__ == "__main__":
    main()
