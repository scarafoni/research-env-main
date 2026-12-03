"""
Exa API Client.

Exa is a search API that provides web and news search capabilities.
API Docs: https://docs.exa.ai/
"""

import logging
from typing import Optional

import httpx
from pydantic import BaseModel, Field

from paper_search.models.source import PaperSearchResult, PaperSearchResponse

logger = logging.getLogger(__name__)

EXA_API_URL = "https://api.exa.ai/search"


class ExaSearchRequest(BaseModel):
    """Request body for Exa API."""

    query: str
    numResults: int = Field(default=10, ge=1, le=100)
    type: str = "auto"  # auto, neural, keyword
    contents: dict = Field(default_factory=dict)
    category: Optional[str] = None  # news, research, blog, etc.


class ExaSearchResult(BaseModel):
    """Single result from Exa API."""

    id: str
    title: str
    url: str
    text: Optional[str] = None
    publishedDate: Optional[str] = None
    authors: Optional[list[str]] = None


class ExaSearchResponse(BaseModel):
    """Response from Exa API."""

    results: list[ExaSearchResult]
    totalResults: int


class ExaError(Exception):
    """Exa API error."""

    pass


class ExaClient:
    """
    Client for Exa API.

    Provides web and news search capabilities.
    Requires API key in x-api-key header.
    """

    def __init__(self, api_key: Optional[str] = None, timeout: float = 30.0):
        """
        Initialize Exa client.

        Args:
            api_key: Exa API key.
            timeout: Request timeout in seconds.
        """
        self.api_key = api_key
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "ExaClient":
        """Async context manager entry."""
        headers = {"User-Agent": "academic-research-tool/1.0"}
        if self.api_key:
            headers["x-api-key"] = self.api_key

        self._client = httpx.AsyncClient(timeout=self.timeout, headers=headers)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit."""
        if self._client:
            await self._client.aclose()
            self._client = None

    async def search(
        self,
        query: str,
        limit: int = 25,
        search_type: str = "auto",
        category: Optional[str] = None,
    ) -> PaperSearchResponse:
        """
        Search using Exa API.

        Args:
            query: Search query.
            limit: Max results (max 100).
            search_type: Type of search (auto, neural, keyword).
            category: Category filter (news, research, blog, etc.).

        Returns:
            PaperSearchResponse with results.
        """
        if not self._client:
            raise ExaError("Client not initialized. Use async context manager.")

        # Build request body
        request_body = ExaSearchRequest(
            query=query,
            numResults=min(limit, 100),
            type=search_type,
            contents={"text": True} if search_type != "news" else {"text": True},
            category=category,
        )

        try:
            response = await self._client.post(
                EXA_API_URL, json=request_body.model_dump(exclude_none=True)
            )
            response.raise_for_status()
            data = response.json()

            # Parse results
            papers = []
            for result in data.get("results", []):
                paper = self._parse_exa_result(result, category or search_type)
                if paper:
                    papers.append(paper)

            return PaperSearchResponse(
                query=query,
                total_results=data.get("totalResults", 0),
                results=papers,
                next_offset=None,  # Exa doesn't support pagination
            )

        except httpx.HTTPStatusError as e:
            body = e.response.text[:500] if e.response.text else "(empty)"
            logger.error(f"Exa API error: {e.response.status_code} - {body}")
            raise ExaError(f"API error: {e.response.status_code} - {body}")
        except httpx.HTTPError as e:
            logger.error(f"Exa request failed: {e}")
            raise ExaError(f"Request failed: {e}")

    def _parse_exa_result(
        self, result: dict, source_type: str
    ) -> Optional[PaperSearchResult]:
        """Parse Exa result into PaperSearchResult format."""
        try:
            # Determine source_api based on category/type
            if source_type == "news":
                source_api = "exa_news"
            elif source_type == "tweet":
                source_api = "exa_twitter"
            else:
                source_api = "exa_web"

            # Extract authors if available
            authors = []
            if result.get("authors"):
                for author_name in result["authors"]:
                    authors.append(
                        {
                            "name": author_name,
                            "author_id": None,
                            "affiliation": None,
                            "orcid": None,
                        }
                    )

            # Extract publication year from publishedDate if available
            publication_year = None
            if result.get("publishedDate"):
                try:
                    # Try to parse year from date string
                    date_parts = result["publishedDate"].split("-")
                    if len(date_parts) >= 1:
                        publication_year = int(date_parts[0])
                except ValueError:
                    pass

            return PaperSearchResult(
                paper_id=result["id"],
                doi=None,  # Exa doesn't provide DOI
                arxiv_id=None,  # Exa doesn't provide arXiv ID
                title=result["title"],
                authors=authors,
                abstract=(result["text"][:500] + "...")
                if result.get("text") and len(result["text"]) > 500
                else result.get("text"),
                publication_year=publication_year,
                venue=None,  # Exa doesn't provide venue info
                is_open_access=True,  # Assume web content is open access
                pdf_url=result["url"],
                citation_count=None,  # Exa doesn't provide citation count
                reference_count=None,  # Exa doesn't provide reference count
                source_api=source_api,
            )

        except Exception as e:
            logger.warning(f"Failed to parse Exa result: {e}")
            return None


# Convenience functions for specific search types
async def search_exa_web(
    query: str,
    limit: int = 25,
    api_key: Optional[str] = None,
) -> PaperSearchResponse:
    """
    Search web content using Exa (general web search).

    Args:
        query: Search query.
        limit: Max results.
        api_key: Exa API key.

    Returns:
        PaperSearchResponse with results.
    """
    async with ExaClient(api_key=api_key) as client:
        return await client.search(
            query, limit=limit, search_type="auto", category=None
        )


async def search_exa_news(
    query: str,
    limit: int = 25,
    api_key: Optional[str] = None,
) -> PaperSearchResponse:
    """
    Search news content using Exa.

    Args:
        query: Search query.
        limit: Max results.
        api_key: Exa API key.

    Returns:
        PaperSearchResponse with results.
    """
    async with ExaClient(api_key=api_key) as client:
        return await client.search(
            query, limit=limit, search_type="auto", category="news"
        )


async def search_exa_twitter(
    query: str,
    limit: int = 25,
    api_key: Optional[str] = None,
) -> PaperSearchResponse:
    """
    Search Twitter/X posts using Exa's tweet category.

    Args:
        query: Search query (e.g. "from:tom_doerr AI tools").
        limit: Max results.
        api_key: Exa API key.

    Returns:
        PaperSearchResponse with tweet results. The pdf_url field
        contains the tweet URL; abstract contains the tweet text.
    """
    async with ExaClient(api_key=api_key) as client:
        return await client.search(
            query, limit=limit, search_type="neural", category="tweet"
        )
