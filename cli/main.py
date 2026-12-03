"""research — portable research toolkit CLI.

Commands:
  serve    Run the paper_search API server.
  mcp      Start the research MCP server (stdio, for OpenCode integration).
  ingest   Extract a PDF to TEI XML via GROBID.
"""

from __future__ import annotations

import asyncio

import typer

app = typer.Typer(
    name="research",
    help="Portable research toolkit: paper search, MCP server, knowledge base.",
    no_args_is_help=True,
    add_completion=False,
)


@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", "--host", help="Bind host."),
    port: int = typer.Option(8003, "--port", help="Bind port."),
) -> None:
    """Run the paper_search API server."""
    import uvicorn

    uvicorn.run("paper_search.app:app", host=host, port=port)


@app.command()
def mcp() -> None:
    """Start the research MCP server (stdio mode).

    Register in OpenCode by adding to opencode.json:

      "mcp": {
        "research": {
          "type": "local",
          "command": ["research", "mcp"]
        }
      }

    Tools exposed: search_papers, search_github, save_claim,
                   ingest_pdf, render_pdf, list_claims.
    """
    from research_mcp.server import main

    main()


@app.command()
def ingest(
    pdf: str = typer.Argument(..., help="Path to a PDF file to extract."),
    grobid_url: str = typer.Option(
        None, "--grobid-url", help="Override GROBID base URL."
    ),
) -> None:
    """Extract a PDF to TEI XML via GROBID. Writes <name>.grobid.tei.xml."""
    from research_worker.grobid import grobid_ingest

    result = asyncio.run(grobid_ingest(pdf, grobid_url))
    if result.get("error"):
        typer.secho(result["error"], fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    typer.secho(
        f"TEI written: {result['tei_path']} ({result['tei_bytes']} bytes)",
        fg=typer.colors.GREEN,
    )


if __name__ == "__main__":
    app()
