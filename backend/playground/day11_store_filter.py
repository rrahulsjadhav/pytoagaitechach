"""Day 11 Try it 3: persist chunks in Chroma and compare metrics and filters."""

import argparse
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import chromadb
import yaml
from day11_embed_compare import MODEL, embed_texts
from llm_settings import LLMSettings
from openai import OpenAI

PLAYGROUND_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = PLAYGROUND_DIR.parents[1]
DEFAULT_KB_DIR = REPOSITORY_ROOT / "data" / "kb"
DEFAULT_STORE_DIR = REPOSITORY_ROOT / "data" / "chroma_day11_try3"
COLLECTION_COSINE = "atlas_kb"
COLLECTION_L2 = "atlas_kb_l2"
EXERCISE_MARKER = "day11_try3"
METRIC_QUESTION = "VPN keeps dropping at home"
FILTER_QUESTION = "How do I reset it?"
FILTER_TEAM = "network"


@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    metadata: dict[str, str | int]


@dataclass(frozen=True)
class SearchHit:
    id: str
    text: str
    metadata: dict[str, Any]
    distance: float


def _read_markdown(path: Path) -> tuple[dict[str, Any], str]:
    content = path.read_text(encoding="utf-8")
    if not content.startswith("---\n"):
        raise ValueError(f"{path} must begin with YAML front matter.")
    _, front_matter, remainder = content.split("---\n", 2)
    metadata = yaml.safe_load(front_matter)
    if not isinstance(metadata, dict):
        raise TypeError(f"{path} front matter must be a YAML mapping.")
    return metadata, remainder.strip()


def _team(metadata: dict[str, Any], path: Path) -> str:
    tags = metadata.get("tags", [])
    if not isinstance(tags, list):
        raise TypeError(f"{path} front matter 'tags' must be a list.")
    known_teams = {"network", "identity", "hardware", "software", "finance"}
    for tag in tags:
        normalized = str(tag).strip().lower()
        if normalized in known_teams:
            return normalized
    owner = metadata.get("owner")
    if isinstance(owner, str) and owner.strip():
        return owner.strip().lower()
    raise ValueError(f"{path} needs a team tag or owner in its front matter.")


def _updated(metadata: dict[str, Any], path: Path) -> int:
    value = metadata.get("updated")
    if isinstance(value, (date, datetime)):
        return int(value.strftime("%Y%m%d"))
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) != 8:
        raise ValueError(f"{path} front matter needs an updated date in YYYY-MM-DD format.")
    return int(digits)


def chunk_markdown(path: Path, *, size: int = 180, overlap: int = 30) -> list[Chunk]:
    """Split a KB article by headings, keeping article and section context."""
    if size < 1 or overlap < 0 or overlap >= size:
        raise ValueError("size must be positive and overlap must be in [0, size).")
    source_metadata, body = _read_markdown(path)
    title_match = re.search(r"^#\s+(.+)$", body, flags=re.MULTILINE)
    if title_match is None:
        raise ValueError(f"{path} must contain a Markdown title (# ...).")
    title = title_match.group(1).strip()
    doc_id = f"kb-{path.stem}"
    tags = source_metadata.get("tags", [])
    try:
        relative_url = path.relative_to(REPOSITORY_ROOT).as_posix()
    except ValueError:
        relative_url = path.resolve().as_uri()
    metadata: dict[str, str | int] = {
        "doc_id": doc_id,
        "title": title,
        "team": _team(source_metadata, path),
        "status": str(source_metadata.get("status", "published")),
        "updated": _updated(source_metadata, path),
        "url": relative_url,
        "owner": str(source_metadata.get("owner", "unknown")),
        "tags": ", ".join(str(tag) for tag in tags),
        "exercise": EXERCISE_MARKER,
    }

    section_blocks = re.split(r"^##\s+", body, flags=re.MULTILINE)
    sections = []
    for block in section_blocks[1:]:
        heading, separator, section_body = block.partition("\n")
        if separator and section_body.strip():
            sections.append((heading.strip(), section_body.strip()))
    if not sections:
        sections = [(title, body)]

    chunks: list[Chunk] = []
    step = size - overlap
    for heading, section_body in sections:
        words = section_body.split()
        for offset in range(0, max(len(words) - overlap, 1), step):
            text = f"{title} > {heading}\n" + " ".join(words[offset : offset + size])
            chunks.append(
                Chunk(
                    id=f"{doc_id}:{len(chunks)}",
                    text=text,
                    metadata=metadata.copy(),
                )
            )
    return chunks


def load_chunks(kb_dir: Path = DEFAULT_KB_DIR) -> list[Chunk]:
    """Load and heading-chunk every Markdown article in the shared KB folder."""
    if not kb_dir.is_dir():
        raise FileNotFoundError(f"Knowledge-base directory does not exist: {kb_dir}")
    paths = sorted(kb_dir.glob("*.md"))
    if not paths:
        raise FileNotFoundError(f"No Markdown knowledge-base documents found in {kb_dir}")
    return [chunk for path in paths for chunk in chunk_markdown(path)]


def create_collections(client: Any) -> tuple[Any, Any]:
    """Create persistent cosine and default-L2 collections for this exercise."""
    cosine = client.get_or_create_collection(
        name=COLLECTION_COSINE,
        metadata={"hnsw:space": "cosine"},
    )
    l2 = client.get_or_create_collection(name=COLLECTION_L2)

    cosine_metric = (cosine.metadata or {}).get("hnsw:space")
    l2_metric = (l2.metadata or {}).get("hnsw:space", "l2")
    if cosine_metric != "cosine":
        raise RuntimeError(
            f"{COLLECTION_COSINE} must use cosine distance, got {cosine_metric!r}."
        )
    if l2_metric != "l2":
        raise RuntimeError(f"{COLLECTION_L2} must use default L2 distance, got {l2_metric!r}.")
    return cosine, l2


def index_chunks(
    collection: Any, chunks: list[Chunk], vectors: Any
) -> None:
    """Upsert chunks under stable ids, replacing this run's prior records."""
    old = collection.get(where={"exercise": EXERCISE_MARKER}, include=[])
    old_ids = old.get("ids", [])
    if old_ids:
        collection.delete(ids=old_ids)
    collection.upsert(
        ids=[chunk.id for chunk in chunks],
        documents=[chunk.text for chunk in chunks],
        embeddings=vectors.tolist(),
        metadatas=[chunk.metadata for chunk in chunks],
    )


def search(
    collection: Any,
    query_vector: Any,
    *,
    k: int = 5,
    team: str | None = None,
) -> list[SearchHit]:
    """Query Chroma, applying the metadata filter before its top-k limit."""
    if k < 1:
        raise ValueError("k must be at least 1.")
    count = collection.count()
    if count == 0:
        return []
    where = {"team": team} if team is not None else None
    result = collection.query(
        query_embeddings=[query_vector.tolist()],
        n_results=min(k, count),
        where=where,
        include=["documents", "metadatas", "distances"],
    )
    ids = result["ids"][0]
    documents = result["documents"][0]
    metadatas = result["metadatas"][0]
    distances = result["distances"][0]
    return [
        SearchHit(
            id=item_id,
            text=document,
            metadata=metadata,
            distance=float(distance),
        )
        for item_id, document, metadata, distance in zip(
            ids, documents, metadatas, distances, strict=True
        )
    ]


def _print_hits(label: str, hits: list[SearchHit], *, metric: str) -> None:
    print(f"\n{label}")
    if not hits:
        print("  No matches.")
        return
    print(f"  {'rank':>4} {'chunk id':<24} {'team':<10} {'score':>10}  title")
    for rank, hit in enumerate(hits, start=1):
        if metric == "cosine":
            score = f"{1.0 - hit.distance:.4f} cosine"
        else:
            score = f"{hit.distance:.4f} L2 squared"
        print(
            f"  {rank:>4} {hit.id:<24} {hit.metadata['team']:<10} "
            f"{score:>16}  {hit.metadata['title']}"
        )


def run_demo(
    client: OpenAI,
    *,
    kb_dir: Path = DEFAULT_KB_DIR,
    store_dir: Path = DEFAULT_STORE_DIR,
    k: int = 5,
    filter_team: str = FILTER_TEAM,
) -> None:
    chunks = load_chunks(kb_dir)
    questions = [METRIC_QUESTION, FILTER_QUESTION]
    embeddings, input_tokens = embed_texts(
        client,
        [chunk.text for chunk in chunks] + questions,
        model=MODEL,
    )
    chunk_vectors = embeddings[: len(chunks)]
    metric_query = embeddings[len(chunks)]
    filter_query = embeddings[len(chunks) + 1]

    store_dir.mkdir(parents=True, exist_ok=True)
    chroma = chromadb.PersistentClient(path=str(store_dir))
    cosine, l2 = create_collections(chroma)
    index_chunks(cosine, chunks, chunk_vectors)
    index_chunks(l2, chunks, chunk_vectors)

    print(f"Model: {MODEL}; embedding input tokens: {input_tokens}")
    print(f"Loaded {len(chunks)} chunks from {kb_dir}")
    print(
        f"Collections: {cosine.name} ({cosine.metadata['hnsw:space']}) and "
        f"{l2.name} (default L2)"
    )
    print(
        f"Indexed counts after repeat-safe upsert: cosine={cosine.count()}, "
        f"L2={l2.count()}"
    )

    cosine_hits = search(cosine, metric_query, k=k)
    l2_hits = search(l2, metric_query, k=k)
    _print_hits(f"Cosine query: {METRIC_QUESTION!r}", cosine_hits, metric="cosine")
    _print_hits(f"Default-L2 query: {METRIC_QUESTION!r}", l2_hits, metric="l2")
    cosine_order = [hit.id for hit in cosine_hits]
    l2_order = [hit.id for hit in l2_hits]
    if cosine_order == l2_order:
        print(
            "\nMetric comparison: this query keeps the same chunk order, but the "
            "scores/distances are on different scales."
        )
    else:
        print("\nMetric comparison: cosine and L2 produce different chunk rankings.")

    unfiltered = search(cosine, filter_query, k=k)
    filtered = search(cosine, filter_query, k=k, team=filter_team)
    _print_hits(
        f"Unfiltered cosine query: {FILTER_QUESTION!r}",
        unfiltered,
        metric="cosine",
    )
    _print_hits(
        f"Cosine query filtered to team={filter_team!r}: {FILTER_QUESTION!r}",
        filtered,
        metric="cosine",
    )

    # This intentionally demonstrates the wrong order: retrieve top-k globally,
    # then filter locally. Eligible chunks outside those k results are lost.
    postfiltered = [
        hit for hit in search(cosine, filter_query, k=k) if hit.metadata["team"] == filter_team
    ]
    print(
        f"\nFilter-after-top-{k} returned {len(postfiltered)} "
        f"{filter_team!r} chunks; filter-before-top-{k} returned "
        f"{len(filtered)}."
    )
    demonstration_k = min(2, k)
    global_top = search(cosine, filter_query, k=demonstration_k)
    postfiltered_top = [
        hit
        for hit in global_top
        if hit.metadata["team"] == filter_team
    ]
    filtered_top = search(
        cosine,
        filter_query,
        k=demonstration_k,
        team=filter_team,
    )
    print(
        f"Smaller top-{demonstration_k} example: filter-after returns "
        f"{[hit.id for hit in postfiltered_top]}; filter-before returns "
        f"{[hit.id for hit in filtered_top]}."
    )
    print(f"Persisted Chroma data: {store_dir}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kb-dir", type=Path, default=DEFAULT_KB_DIR)
    parser.add_argument("--store-dir", type=Path, default=DEFAULT_STORE_DIR)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--filter-team", default=FILTER_TEAM)
    args = parser.parse_args(argv)
    if args.top_k < 1:
        parser.error("--top-k must be at least 1.")

    settings = LLMSettings()
    run_demo(
        settings.create_client(),
        kb_dir=args.kb_dir,
        store_dir=args.store_dir,
        k=args.top_k,
        filter_team=args.filter_team,
    )


if __name__ == "__main__":
    main()
