"""
Sources (Academic Papers) API routes.

Paper search across multiple academic databases.
"""

import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from paper_search.models.source import (
    PaperSearchRequest,
    PaperSearchResponse,
)
from paper_search.services.semantic_scholar import (
    SemanticScholarClient,
    SemanticScholarError,
)
from paper_search.services.multi_source_search import (
    MultiSourceSearchService,
    MultiSourceSearchResult,
    SearchSource,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/search",
    response_model=PaperSearchResponse,
    summary="Search for papers",
    description="Search academic databases for papers matching a query.",
)
async def search_papers(
    request: PaperSearchRequest,
) -> PaperSearchResponse:
    """
    Search for academic papers.
    
    Uses Semantic Scholar API. Results can be added to the project.
    """
    try:
        async with SemanticScholarClient() as client:
            results = await client.search(
                query=request.query,
                limit=request.limit,
                year_from=request.year_from,
                year_to=request.year_to,
                open_access_only=request.open_access_only,
                fields_of_study=request.fields_of_study or None,
            )
        
        logger.info(f"Search '{request.query}' returned {len(results.results)} results")
        return results
        
    except SemanticScholarError as e:
        if e.status_code == 429:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please try again later.",
            )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Search API error: {e.message}",
        )


@router.post(
    "/search/multi",
    response_model=MultiSourceSearchResult,
    summary="Search multiple sources",
    description="Search multiple academic databases in parallel (OpenAlex, arXiv, PubMed, CrossRef, CORE).",
)
async def search_papers_multi(
    query: str = Query(..., min_length=1, max_length=1000, description="Search query"),
    limit_per_source: int = Query(25, ge=1, le=100, description="Max results per source"),
    sources: Optional[list[SearchSource]] = Query(
        None,
        description="Sources to search (default: openalex, arxiv, crossref)",
    ),
    year_from: Optional[int] = Query(None, description="Minimum publication year"),
    year_to: Optional[int] = Query(None, description="Maximum publication year"),
    deduplicate: bool = Query(True, description="Remove duplicates by DOI"),
) -> MultiSourceSearchResult:
    """
    Search multiple academic paper databases in parallel.
    
    Available sources:
    - **openalex**: Free, comprehensive, no rate limits (default)
    - **arxiv**: CS, physics, math preprints
    - **pubmed**: Biomedical and life sciences
    - **crossref**: DOI registry, extensive metadata
    - **core**: Open access papers (may require API key for full access)
    - **semantic_scholar**: Comprehensive but strict rate limits
    
    Results are deduplicated by DOI and sorted by completeness of metadata.
    """
    try:
        service = MultiSourceSearchService()
        results = await service.search(
            query=query,
            sources=sources,
            limit_per_source=limit_per_source,
            year_from=year_from,
            year_to=year_to,
            deduplicate=deduplicate,
        )
        
        logger.info(
            f"Multi-source search '{query}' returned {results.total_results} results "
            f"from {len(results.source_counts)} sources"
        )
        
        if results.errors:
            logger.warning(f"Search errors: {results.errors}")
        
        return results
        
    except Exception as e:
        logger.exception(f"Multi-source search error: {e}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Search error: {str(e)}",
        )


