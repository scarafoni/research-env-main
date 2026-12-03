"""
API routes package.

All route modules are imported here for easy access.
"""

from paper_search.api.routes import (
    health,
    sources,
    search,
)

__all__ = [
    "health",
    "sources",
    "search",
]
