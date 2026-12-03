"""GROBID PDF -> TEI XML ingestion.

Plain async helper shared by the ``ingest_pdf`` Temporal activity and the
``research ingest`` CLI command, so PDF extraction works with or without a
running worker.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import httpx

from .config import config

logger = logging.getLogger(__name__)


async def grobid_ingest(pdf_path: str, grobid_url: Optional[str] = None) -> dict:
    """POST a PDF to GROBID and write the TEI XML alongside the source file."""
    src = Path(pdf_path)
    if not src.is_file():
        return {"error": f"PDF not found: {pdf_path}"}

    base = (grobid_url or config.grobid_url).rstrip("/")
    endpoint = base + "/api/processFulltextDocument"
    logger.info("GROBID ingest: %s -> %s", src.name, endpoint)

    try:
        async with httpx.AsyncClient(timeout=300) as client:
            with src.open("rb") as fh:
                resp = await client.post(
                    endpoint,
                    files={"input": (src.name, fh, "application/pdf")},
                    data={"consolidateHeader": "1"},
                )
        resp.raise_for_status()
    except httpx.HTTPStatusError as e:
        return {
            "error": f"GROBID HTTP {e.response.status_code}: {e.response.text[:300]}"
        }
    except httpx.HTTPError as e:
        return {"error": f"GROBID request failed: {e}"}

    tei_xml = resp.text
    tei_path = src.parent / f"{src.stem}.grobid.tei.xml"
    tei_path.write_text(tei_xml, encoding="utf-8")
    logger.info("TEI written: %s (%d bytes)", tei_path, len(tei_xml))

    return {
        "pdf_path": str(src),
        "tei_path": str(tei_path),
        "tei_bytes": len(tei_xml),
    }
