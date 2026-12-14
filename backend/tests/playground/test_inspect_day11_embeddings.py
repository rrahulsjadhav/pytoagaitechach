import numpy as np
from inspect_day11_embeddings import display_artifact


def test_display_artifact_prints_metadata_and_vector_preview(capsys) -> None:
    artifact = {
        "format_version": 1,
        "model": "text-embedding-3-small",
        "texts": ["VPN works"],
        "vectors": np.asarray([[0.1, 0.2, 0.3]], dtype=np.float32),
    }

    display_artifact(artifact)

    output = capsys.readouterr().out
    assert "Model: text-embedding-3-small" in output
    assert "Vector shape: (1, 3)" in output
    assert "'VPN works'" in output
    assert "vector=[0.100000, 0.200000, 0.300000]" in output


def test_display_artifact_can_print_full_vector(capsys) -> None:
    artifact = {
        "format_version": 1,
        "model": "text-embedding-3-small",
        "texts": ["VPN works"],
        "vectors": np.asarray([[0.1, 0.2, 0.3]], dtype=np.float32),
    }

    display_artifact(artifact, full_vectors=True)

    assert "vector=[0.1, 0.2, 0.3]" in capsys.readouterr().out
