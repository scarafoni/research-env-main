"""Tests for the flat-file + SQLite persistence layer."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from research_worker import persistence
from research_worker.persistence import save_claim_candidates


@pytest.fixture
def kb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolated knowledge-base root with the SQLite db redirected to tmp."""
    root = tmp_path / "knowledge-base"
    root.mkdir()
    monkeypatch.setattr(persistence.config, "kb_root", str(root), raising=False)
    monkeypatch.setattr(
        persistence.config,
        "research_db_path",
        str(tmp_path / "runs.db"),
        raising=False,
    )
    return root


def test_save_claim_candidates_writes_source_and_claim(kb: Path) -> None:
    result = save_claim_candidates(
        topic="Vector Databases",
        content="# Vector Databases\n\nThey index high-dimensional embeddings.\n",
        confidence="MODERATE",
        framing="what-it-is",
    )

    source_path = Path(result["source_path"])
    claim_path = Path(result["claim_path"])

    assert source_path.is_file()
    assert claim_path.is_file()
    assert source_path.parent == kb / "sources"
    assert claim_path.parent == kb / "claims" / "what-it-is"

    claim_text = claim_path.read_text(encoding="utf-8")
    assert "status: candidate" in claim_text
    assert "confidence: MODERATE" in claim_text
    assert "sha256:" in claim_text
    assert result["cluster"] == "vector-databases"


def test_save_claim_candidates_records_run_in_sqlite(
    kb: Path, tmp_path: Path
) -> None:
    result = save_claim_candidates(
        topic="Retrieval Augmented Generation",
        content="RAG grounds generation in retrieved documents.\n",
    )

    db = tmp_path / "runs.db"
    assert db.is_file()
    conn = sqlite3.connect(str(db))
    try:
        row = conn.execute(
            "SELECT topic, claim_path FROM research_runs WHERE id = ?",
            (result["run_id"],),
        ).fetchone()
    finally:
        conn.close()

    assert row is not None
    assert row[0] == "Retrieval Augmented Generation"
    assert row[1] == result["claim_path"]


def test_save_claim_candidates_rejects_bad_framing(kb: Path) -> None:
    with pytest.raises(ValueError, match="framing"):
        save_claim_candidates(topic="t", content="c", framing="nonsense")


def test_save_claim_candidates_rejects_bad_confidence(kb: Path) -> None:
    with pytest.raises(ValueError, match="confidence"):
        save_claim_candidates(topic="t", content="c", confidence="WILD-GUESS")


def test_slugify_handles_empty_input() -> None:
    assert persistence._slugify("   ") == "untitled"
    assert persistence._slugify("Hello, World!") == "hello-world"
