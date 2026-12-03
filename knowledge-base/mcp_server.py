#!/usr/bin/env python3
"""
Knowledge Base MCP Server

Exposes two tools to agents:
  - search_claims: keyword search over canonical claims/ facts
  - search_wiki:   semantic search over wiki/concepts/ via llmwiki

Run via: python3 mcp_server.py
"""

import subprocess
import sys
import os

# Ensure search_claims module is importable
KB_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KB_DIR)

import search_claims as _sc  # noqa: E402

from mcp.server.fastmcp import FastMCP  # noqa: E402

mcp = FastMCP("knowledge-base")

NVM_SETUP = "source ~/.nvm/nvm.sh && nvm use 24 --silent"


@mcp.tool()
def search_claims(keywords: str, limit: int = 20, include_all: bool = False) -> str:
    """
    Search the knowledge base for atomic verified facts.

    Searches only `status: canonical` claims by default, sorted by confidence
    (ESTABLISHED → STRONG → MODERATE → ...). Returns matching claims with their
    claim ID and confidence tier.

    Use this for specific facts, commitments, or any time you need a citable
    source with a claim ID.

    Args:
        keywords:    Space-separated search terms (all must match)
        limit:       Max results to return (default 20)
        include_all: If True, include non-canonical (draft/disputed) claims too
    """
    results = _sc.search(keywords, canonical_only=not include_all, limit=limit)

    if not results:
        qualifier = "canonical " if not include_all else ""
        return f"No {qualifier}claims found for: {keywords!r}"

    lines = [f"Found {len(results)} claim(s) for {keywords!r}:\n"]
    for r in results:
        lines.append(f"[{r['id']}] ({r['confidence']}) {r['body']}")
    return "\n".join(lines)


@mcp.tool()
def search_wiki(query: str) -> str:
    """
    Semantic search over the wiki (wiki/concepts/).

    Uses llmwiki to return a synthesized narrative answer. Best for "what is",
    "how does", "explain" style questions about topics in this knowledge base.

    Args:
        query: Natural language question or topic
    """
    cmd = f'{NVM_SETUP} && llmwiki query "{query}"'
    result = subprocess.run(
        ["bash", "-c", cmd],
        capture_output=True,
        text=True,
        cwd=KB_DIR,
        timeout=30,
    )
    output = result.stdout.strip()
    if not output and result.returncode != 0:
        return f"llmwiki error (exit {result.returncode}): {result.stderr.strip()}"
    return output or "(no results)"


if __name__ == "__main__":
    mcp.run(transport="stdio")
