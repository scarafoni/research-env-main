from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import httpx
from fastmcp import FastMCP

from research_worker.config import config

mcp = FastMCP(
    "research",
    instructions=(
        "Research toolkit: search academic papers, save findings to the knowledge base, "
        "ingest PDFs via GROBID, and render reports as PDF. "
        "Use search_papers to find sources, save_claim to persist findings, "
        "search_github for technology adoption signals."
    ),
)

_SEARCH_TIMEOUT = 120
_GITHUB_TIMEOUT = 30


@mcp.tool()
async def search_papers(
    query: str,
    sources: Optional[list[str]] = None,
    limit_per_source: int = 20,
    year_from: Optional[int] = None,
    year_to: Optional[int] = None,
) -> str:
    """Search academic papers and web content via the paper search API.

    sources: openalex, arxiv, pubmed, crossref, semantic_scholar, core,
             exa_web (web/blog content), exa_news (news articles).
             Defaults to openalex + arxiv + crossref.
    Returns titles, authors, abstracts, DOIs, and URLs.
    """
    url = config.paper_search_url.rstrip("/") + "/api/search"
    payload: dict[str, Any] = {
        "query": query,
        "limit_per_source": limit_per_source,
        "deduplicate": True,
    }
    if sources:
        payload["sources"] = sources
    if year_from is not None:
        payload["year_from"] = year_from
    if year_to is not None:
        payload["year_to"] = year_to

    try:
        async with httpx.AsyncClient(timeout=_SEARCH_TIMEOUT) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
    except httpx.ConnectError:
        return (
            f"Cannot connect to paper search API at {config.paper_search_url}. "
            "Start it with: research serve"
        )
    except httpx.HTTPStatusError as e:
        return f"Paper search API error (HTTP {e.response.status_code}): {e.response.text[:400]}"
    except Exception as e:
        return f"Search error: {e}"

    total = data.get("total_results", 0)
    source_counts = data.get("source_counts", {})
    results = data.get("results", [])
    errors = data.get("errors", {})

    lines = [f"Found {total} results: {json.dumps(source_counts)}"]
    if errors:
        lines.append(f"Errors: {json.dumps(errors)}")
    lines.append(f"\nResults ({len(results)}):")

    for i, r in enumerate(results, 1):
        title = r.get("title", "Untitled")
        authors = r.get("authors", [])
        author_str = ", ".join(
            a.get("name", "") if isinstance(a, dict) else str(a)
            for a in authors[:3]
        )
        if len(authors) > 3:
            author_str += " et al."
        year = r.get("publication_year", "")
        source_api = r.get("source_api", "")
        doi = r.get("doi", "")
        result_url = r.get("pdf_url", "")
        abstract = r.get("abstract", "")
        if abstract and len(abstract) > 200:
            abstract = abstract[:200] + "..."
        lines.append(
            f"\n[{i}] {title}"
            f"\n    Authors: {author_str or 'N/A'}"
            f"\n    Year: {year or 'N/A'} | Source: {source_api}"
            f"\n    DOI: {doi or 'N/A'}"
            f"\n    URL: {result_url or 'N/A'}"
            f"\n    Abstract: {abstract or 'N/A'}"
        )
    return "\n".join(lines)


@mcp.tool()
async def search_github(
    query: str,
    sort: str = "stars",
    max_results: int = 20,
) -> str:
    """Search GitHub repositories for technology adoption signals.

    Returns stars, forks, language, topics, and URLs.
    sort: stars (default), forks, updated, created.
    Supports GitHub qualifiers: topic:, language:, stars:>N, org:, etc.
    """
    github_token = os.getenv("GITHUB_TOKEN") or config.github_token
    headers: dict[str, str] = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if github_token:
        headers["Authorization"] = f"token {github_token}"

    valid_sorts = {"stars", "forks", "updated", "created"}
    if sort not in valid_sorts:
        sort = "stars"

    params: dict[str, Any] = {
        "q": query,
        "sort": sort,
        "order": "desc",
        "per_page": min(max(1, max_results), 30),
    }

    try:
        async with httpx.AsyncClient(timeout=_GITHUB_TIMEOUT) as client:
            resp = await client.get(
                "https://api.github.com/search/repositories",
                params=params,
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPStatusError as e:
        return f"GitHub API error (HTTP {e.response.status_code}): {e.response.text[:400]}"
    except Exception as e:
        return f"GitHub search error: {e}"

    items = data.get("items", [])
    total = data.get("total_count", 0)
    lines = [f"GitHub: '{query}' — {total} total (showing {len(items)}, sorted by {sort})"]

    for i, repo in enumerate(items, 1):
        name = repo.get("full_name", "")
        desc = repo.get("description") or "(no description)"
        stars = repo.get("stargazers_count", 0)
        forks = repo.get("forks_count", 0)
        lang = repo.get("language") or "unknown"
        topics = ", ".join(repo.get("topics", [])) or "none"
        pushed = repo.get("pushed_at", "")[:10]
        repo_url = repo.get("html_url", "")
        lines.append(
            f"\n[{i}] {name}  |  {stars:,} stars  |  {forks:,} forks  |  {lang}"
            f"\n    {desc}"
            f"\n    Topics: {topics} | Last pushed: {pushed}"
            f"\n    {repo_url}"
        )
    return "\n".join(lines)


@mcp.tool()
def save_claim(
    content: str,
    topic: str,
    confidence: str = "MODERATE",
    framing: str = "what-it-is",
) -> str:
    """Save a research finding to the local knowledge base.

    confidence: ESTABLISHED, STRONG, MODERATE, PRELIMINARY
    framing: what-it-is, what-it-does, what-it-promises, architecture, deployment
    """
    from research_worker.persistence import save_claim_candidates

    try:
        result = save_claim_candidates(
            topic=topic,
            content=content,
            confidence=confidence,
            framing=framing,
        )
        return (
            f"Saved claim: {result['claim_path']}\n"
            f"Source:      {result['source_path']}\n"
            f"ID:          {result['claim_id']}"
        )
    except ValueError as e:
        return f"Validation error: {e}"
    except Exception as e:
        return f"Save error: {e}"


@mcp.tool()
async def ingest_pdf(pdf_path: str) -> str:
    """Extract structured text from a PDF via GROBID.

    Writes a .grobid.tei.xml file alongside the PDF and returns its path.
    Requires GROBID to be running (docker compose up grobid).
    """
    from research_worker.grobid import grobid_ingest

    result = await grobid_ingest(pdf_path)
    if result.get("error"):
        return f"GROBID error: {result['error']}"
    return f"TEI written: {result['tei_path']} ({result['tei_bytes']} bytes)"


@mcp.tool()
def render_pdf(
    markdown_content: str,
    title: str,
    topic: str,
    sources_json: str,
) -> str:
    """Render a research report as a styled PDF.

    sources_json: JSON array — each item needs title, url, authors (list), year, source_api.
    Returns the path to the saved PDF in ~/research-output/.
    """
    from research_worker.research_pdf import render_research_pdf

    try:
        sources = json.loads(sources_json)
    except json.JSONDecodeError as e:
        return f"Invalid sources_json: {e}"
    if not isinstance(sources, list):
        return "sources_json must be a JSON array"

    try:
        pdf_bytes = render_research_pdf(
            synthesized_markdown=markdown_content,
            title=title,
            topic=topic,
            question=topic,
            sources=sources,
            source_count=len(sources),
        )
    except Exception as e:
        return f"PDF render error: {e}"

    output_dir = Path.home() / "research-output"
    output_dir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w\s-]", "", topic)[:60].strip().replace(" ", "_")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = output_dir / f"{safe}_{stamp}.pdf"
    path.write_bytes(pdf_bytes)
    return f"PDF saved: {path} ({len(pdf_bytes) // 1024} KB, {len(sources)} sources)"


@mcp.tool()
def list_claims(topic: Optional[str] = None) -> str:
    """List saved claims in the knowledge base, optionally filtered by topic."""
    kb = Path(config.kb_root)
    claims_dir = kb / "claims"
    if not claims_dir.exists():
        return "Knowledge base is empty."

    matches: list[str] = []
    for md_file in sorted(claims_dir.rglob("*.md")):
        name = md_file.stem
        if topic and topic.lower() not in name.lower():
            continue
        matches.append(str(md_file.relative_to(kb)))

    if not matches:
        return f"No claims found{' for topic: ' + topic if topic else ''}."
    return f"{len(matches)} claims:\n" + "\n".join(matches)


def main() -> None:
    mcp.run()
