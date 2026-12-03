"""
Unified Search API Endpoint.

Provides a single endpoint for searching across multiple academic and web sources.
This is the primary search interface for the service.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from paper_search.config import get_settings, Settings
from paper_search.models.source import PaperSearchResult
from paper_search.services.multi_source_search import (
    MultiSourceSearchService,
    SearchSource,
)

logger = logging.getLogger(__name__)

router = APIRouter()


class UnifiedSearchRequest(BaseModel):
    """Request model for unified search endpoint."""

    query: str = Field(..., min_length=1, max_length=1000, description="Search query")
    sources: list[str] = Field(
        default=["openalex", "arxiv", "crossref"],
        description="List of sources to search (openalex, arxiv, crossref, pubmed, core, semantic_scholar, exa_web, exa_news)",
    )
    limit_per_source: int = Field(
        default=25, ge=1, le=100, description="Max results per source"
    )
    year_from: Optional[int] = Field(None, description="Minimum publication year")
    year_to: Optional[int] = Field(None, description="Maximum publication year")
    deduplicate: bool = Field(default=True, description="Remove duplicates by DOI")


class UnifiedSearchResponse(BaseModel):
    """Response model for unified search endpoint."""

    query: str
    total_results: int
    results: list[PaperSearchResult]
    source_counts: dict[str, int]
    errors: dict[str, str]


@router.post(
    "",
    response_model=UnifiedSearchResponse,
    summary="Unified search",
    description="Search across multiple academic and web sources in parallel.",
    tags=["search"],
)
async def unified_search(
    request: UnifiedSearchRequest,
    settings: Settings = Depends(get_settings),
) -> UnifiedSearchResponse:
    """
    Search across multiple sources in parallel.

    This endpoint provides a unified interface for searching academic papers
    and web content from various sources including OpenAlex, arXiv, CrossRef,
    and Exa (web/news).

    Args:
        request: Search request with query and parameters.
        settings: Application settings for API keys.

    Returns:
        Aggregated search results from all sources.
    """
    try:
        # Convert source strings to SearchSource enum
        search_sources = []
        for source_str in request.sources:
            try:
                search_sources.append(SearchSource(source_str))
            except ValueError:
                logger.warning(f"Unknown source '{source_str}', skipping")
                continue

        if not search_sources:
            # Default sources if none provided or all invalid
            search_sources = [
                SearchSource.OPENALEX,
                SearchSource.ARXIV,
                SearchSource.CROSSREF,
            ]

        # Create multi-source search service with API keys from config
        service = MultiSourceSearchService(
            core_api_key=settings.core_api_key,
            semantic_scholar_api_key=settings.semantic_scholar_api_key,
            email=None,  # Use default email
            exa_api_key=settings.exa_api_key,
        )

        # Perform the search
        result = await service.search(
            query=request.query,
            sources=search_sources,
            limit_per_source=request.limit_per_source,
            year_from=request.year_from,
            year_to=request.year_to,
            deduplicate=request.deduplicate,
        )

        # Convert to response model
        return UnifiedSearchResponse(
            query=result.query,
            total_results=result.total_results,
            results=result.results,
            source_counts=result.source_counts,
            errors=result.errors,
        )

    except Exception as e:
        logger.error(f"Search failed: {e}")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")


@router.get(
    "/sources",
    summary="List available sources",
    description="Get list of available search sources.",
    tags=["search"],
)
async def list_sources() -> dict:
    """
    List all available search sources.

    Returns:
        Dictionary of available sources with descriptions.
    """
    sources_info = {
        "openalex": {
            "description": "OpenAlex academic papers",
            "requires_api_key": False,
        },
        "arxiv": {
            "description": "arXiv preprints (CS, physics, math)",
            "requires_api_key": False,
        },
        "crossref": {
            "description": "CrossRef DOI registry",
            "requires_api_key": False,
        },
        "pubmed": {
            "description": "PubMed biomedical literature",
            "requires_api_key": False,
        },
        "core": {
            "description": "CORE open access papers",
            "requires_api_key": True,
        },
        "semantic_scholar": {
            "description": "Semantic Scholar comprehensive academic search",
            "requires_api_key": True,
        },
        "exa_web": {
            "description": "Exa web search (general web content)",
            "requires_api_key": True,
        },
        "exa_news": {
            "description": "Exa news search",
            "requires_api_key": True,
        },
        "exa_twitter": {
            "description": "Exa Twitter/X tweet search (category=tweet)",
            "requires_api_key": True,
        },
    }

    return {"sources": sources_info}
