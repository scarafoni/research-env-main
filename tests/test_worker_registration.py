"""Tests that the MCP server and key modules import cleanly."""

from __future__ import annotations

import importlib

import pytest


@pytest.mark.parametrize(
    "module",
    [
        "research_mcp.server",
        "research_worker.persistence",
        "research_worker.grobid",
        "research_worker.config",
        "cli.main",
        "paper_search.app",
    ],
)
def test_key_modules_import(module: str) -> None:
    importlib.import_module(module)


async def test_mcp_server_has_six_tools() -> None:
    from research_mcp.server import mcp

    tools = await mcp.list_tools()
    names = {t.name for t in tools}
    assert names == {
        "search_papers",
        "search_github",
        "save_claim",
        "ingest_pdf",
        "render_pdf",
        "list_claims",
    }
