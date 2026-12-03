"""
API package for Academic Research Tool.

This package contains all API routes and dependencies.
"""

from fastapi import APIRouter

from paper_search.api.routes import (
    health,
    sources,
    search,
)

# Create main API router
api_router = APIRouter()

api_router.include_router(
    health.router,
    prefix="/health",
    tags=["health"],
)

api_router.include_router(
    sources.router,
    prefix="/sources",
    tags=["sources"],
)

api_router.include_router(
    search.router,
    prefix="/search",
    tags=["search"],
)

__all__ = ["api_router"]
