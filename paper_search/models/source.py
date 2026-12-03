"""
Source (Academic Paper) Pydantic models.

Models for paper search and metadata.
"""

from typing import Optional

from pydantic import BaseModel, Field


class Author(BaseModel):
    """Academic paper author."""
    
    name: str
    author_id: Optional[str] = None  # Semantic Scholar author ID
    affiliation: Optional[str] = None
    orcid: Optional[str] = None


class PaperSearchResult(BaseModel):
    """Search result from academic API (Semantic Scholar, etc.)."""
    
    # Identifiers
    paper_id: str = Field(..., description="External API paper ID")
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    
    # Metadata
    title: str
    authors: list[Author] = []
    abstract: Optional[str] = None
    publication_year: Optional[int] = None
    venue: Optional[str] = None  # Journal/conference name
    
    # Availability
    is_open_access: bool = False
    pdf_url: Optional[str] = None
    
    # Metrics
    citation_count: Optional[int] = None
    reference_count: Optional[int] = None
    
    # Source API
    source_api: str = "semantic_scholar"


class PaperSearchRequest(BaseModel):
    """Request to search for papers."""
    
    query: str = Field(..., min_length=1, max_length=1000)
    limit: int = Field(default=20, ge=1, le=100)
    year_from: Optional[int] = None
    year_to: Optional[int] = None
    open_access_only: bool = False
    fields_of_study: list[str] = []


class PaperSearchResponse(BaseModel):
    """Response from paper search."""
    
    query: str
    total_results: int
    results: list[PaperSearchResult]
    next_offset: Optional[int] = None  # For pagination



