"""
Pydantic models for Academic Research Tool.

This package contains all request/response models.
"""

from paper_search.models.common import (
    APIResponse,
    ErrorResponse,
    HealthResponse,
    PaginatedResponse,
)
from paper_search.models.source import (
    Author,
    PaperSearchRequest,
    PaperSearchResult,
    PaperSearchResponse,
)

__all__ = [
    # Common
    "APIResponse",
    "ErrorResponse",
    "HealthResponse",
    "PaginatedResponse",
    # Source
    "Author",
    "PaperSearchRequest",
    "PaperSearchResult",
    "PaperSearchResponse",
]
