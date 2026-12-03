"""
Service layer for Academic Research Tool.

Contains business logic and external service integrations.
"""

from paper_search.services.semantic_scholar import (
    SemanticScholarClient,
    SemanticScholarError,
    search_papers,
)
from paper_search.services.openalex import (
    OpenAlexClient,
    OpenAlexError,
)
from paper_search.services.arxiv import (
    ArxivClient,
    ArxivError,
    search_arxiv,
)
from paper_search.services.pubmed import (
    PubMedClient,
    PubMedError,
    search_pubmed,
)
from paper_search.services.crossref import (
    CrossRefClient,
    CrossRefError,
    search_crossref,
)
from paper_search.services.core import (
    CoreClient,
    CoreError,
    search_core,
)
from paper_search.services.multi_source_search import (
    MultiSourceSearchService,
    MultiSourceSearchResult,
    SearchSource,
    search_all_sources,
)

__all__ = [
    # Semantic Scholar
    "SemanticScholarClient",
    "SemanticScholarError",
    "search_papers",
    # OpenAlex
    "OpenAlexClient",
    "OpenAlexError",
    # arXiv
    "ArxivClient",
    "ArxivError",
    "search_arxiv",
    # PubMed
    "PubMedClient",
    "PubMedError",
    "search_pubmed",
    # CrossRef
    "CrossRefClient",
    "CrossRefError",
    "search_crossref",
    # CORE
    "CoreClient",
    "CoreError",
    "search_core",
    # Multi-Source Search
    "MultiSourceSearchService",
    "MultiSourceSearchResult",
    "SearchSource",
    "search_all_sources",
]
