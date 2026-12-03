"""Flat-file + SQLite persistence (replaces the Supabase store).

The durable artifact is the knowledge-base claim set validated by
``knowledge-base/verify.py``.  ``save_claim_candidates`` writes a source file
and a citing candidate claim, then logs the run in a local SQLite database.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

from .config import config

VALID_FRAMINGS = {
    "what-it-is",
    "what-it-does",
    "what-it-promises",
    "architecture",
    "deployment",
}
VALID_CONFIDENCE = {"ESTABLISHED", "STRONG", "MODERATE", "PRELIMINARY"}


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower().strip())[:60].strip("-")
    return slug or "untitled"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _kb_root() -> Path:
    return Path(config.kb_root)


def _db_path() -> Path:
    if config.research_db_path:
        return Path(config.research_db_path)
    return _kb_root().parent / ".research" / "runs.db"


def _ensure_db() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS research_runs (
            id TEXT PRIMARY KEY,
            topic TEXT NOT NULL,
            created_at TEXT NOT NULL,
            claim_path TEXT,
            source_path TEXT,
            report_excerpt TEXT
        )
        """
    )
    conn.commit()
    return conn


def _lead_paragraph(markdown: str) -> str:
    para: list[str] = []
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            if para:
                break
            continue
        if not stripped:
            if para:
                break
            continue
        para.append(stripped)
    return " ".join(para)[:1000] or markdown.strip()[:1000] or "No content."


def save_claim_candidates(
    topic: str,
    content: str,
    confidence: str = "MODERATE",
    framing: str = "what-it-is",
    kb_root: Optional[str] = None,
) -> dict:
    """Persist a research report as a verify.py-valid candidate claim.

    Writes the full report into ``knowledge-base/sources/`` and a single
    ``candidate`` claim into ``knowledge-base/claims/<framing>/`` that cites it,
    then records the run in SQLite.  Returns the written paths and identifiers.
    """
    if framing not in VALID_FRAMINGS:
        raise ValueError(f"framing must be one of {sorted(VALID_FRAMINGS)}, got {framing!r}")
    if confidence not in VALID_CONFIDENCE:
        raise ValueError(f"confidence must be one of {sorted(VALID_CONFIDENCE)}, got {confidence!r}")

    root = Path(kb_root) if kb_root else _kb_root()
    slug = _slugify(topic)
    day = date.today().isoformat()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    base = f"{day}-{slug}"
    run_id = f"{slug}-{stamp}"

    sources_dir = root / "sources"
    sources_dir.mkdir(parents=True, exist_ok=True)
    source_rel = f"sources/{base}.md"
    source_body = content if content.endswith("\n") else content + "\n"
    source_front = f"---\nid: src-{run_id}\ntitle: {topic}\ningested_at: {day}\n---\n"
    (root / source_rel).write_text(source_front + source_body, encoding="utf-8")

    # verify.py hashes the post-frontmatter body only, so hash source_body alone.
    sha = _sha256(source_body)

    claims_dir = root / "claims" / framing
    claims_dir.mkdir(parents=True, exist_ok=True)
    claim_id = f"claim-{run_id}"
    claim_rel = f"claims/{framing}/{base}.md"
    claim_text = _lead_paragraph(content)
    claim_front = (
        f"---\nid: {claim_id}\ncluster: {slug}\nstatus: candidate\n"
        f"confidence: {confidence}\nsources:\n"
        f"  - src: {source_rel}\n    sha256: {sha}\n---\n"
    )
    (root / claim_rel).write_text(f"{claim_front}{claim_text}\n", encoding="utf-8")

    conn = _ensure_db()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO research_runs "
            "(id, topic, created_at, claim_path, source_path, report_excerpt) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                run_id,
                topic,
                datetime.now(timezone.utc).isoformat(),
                str(root / claim_rel),
                str(root / source_rel),
                claim_text[:500],
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "run_id": run_id,
        "claim_id": claim_id,
        "claim_path": str(root / claim_rel),
        "source_path": str(root / source_rel),
        "framing": framing,
        "cluster": slug,
        "confidence": confidence,
    }
