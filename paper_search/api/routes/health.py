"""
Health check endpoints.

Provides system health and readiness checks.
"""

import logging
from collections import deque
from datetime import datetime
from typing import Optional

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from paper_search.config import get_settings
from paper_search.models.common import HealthResponse

logger = logging.getLogger(__name__)

# In-memory buffers for diagnostics
_recent_errors: deque = deque(maxlen=100)
_recent_requests: deque = deque(maxlen=100)


def log_error(error: dict) -> None:
    """Add an error to the recent errors buffer."""
    error["timestamp"] = datetime.utcnow().isoformat()
    _recent_errors.append(error)


def log_request(request: dict) -> None:
    """Add a request to the recent requests buffer."""
    request["timestamp"] = datetime.utcnow().isoformat()
    _recent_requests.append(request)

router = APIRouter()


@router.get(
    "",
    response_model=HealthResponse,
    summary="Health check",
    description="Check if the API is healthy and return service status.",
)
async def health_check() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="healthy",
        version=settings.app_version,
        environment=settings.environment,
        timestamp=datetime.utcnow(),
    )


@router.get(
    "/ready",
    summary="Readiness check",
    description="Check if the API is ready to accept traffic.",
)
async def readiness_check() -> dict:
    """
    Check if the API is ready to accept traffic.
    
    This is a lightweight check for load balancers and orchestrators.
    """
    return {"ready": True}


@router.get(
    "/live",
    summary="Liveness check",
    description="Check if the API process is alive.",
)
async def liveness_check() -> dict:
    """
    Check if the API process is alive.
    
    This is the most basic check - if this fails, restart the container.
    """
    return {"alive": True}


# =============================================================================
# Diagnostics Endpoint
# =============================================================================

class ServiceStatus(BaseModel):
    """Status of an external service."""
    name: str
    status: str  # healthy, unhealthy, degraded, unknown
    latency_ms: Optional[float] = None
    message: Optional[str] = None


class DiagnosticsResponse(BaseModel):
    """Comprehensive diagnostics response."""
    timestamp: datetime
    status: str
    version: str
    environment: str
    
    # Service health
    services: list[ServiceStatus]
    
    # Debugging info
    recent_errors: list[dict] = Field(default_factory=list)
    request_logs: list[dict] = Field(default_factory=list)
    
    # Configuration (non-sensitive)
    config: dict = Field(default_factory=dict)


@router.get(
    "/diagnostics",
    response_model=DiagnosticsResponse,
    summary="System diagnostics",
    description="Get system diagnostics including Semantic Scholar connectivity.",
)
async def get_diagnostics() -> DiagnosticsResponse:
    settings = get_settings()
    services = []

    ss_start = datetime.utcnow()
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                "https://api.semanticscholar.org/graph/v1/paper/search?query=test&limit=1"
            )
            ss_latency = (datetime.utcnow() - ss_start).total_seconds() * 1000
            services.append(ServiceStatus(
                name="semantic_scholar",
                status="healthy" if response.status_code == 200 else "degraded",
                latency_ms=ss_latency,
            ))
    except Exception as e:
        services.append(ServiceStatus(
            name="semantic_scholar",
            status="unknown",
            message=str(e)[:100],
        ))

    overall_status = "healthy" if all(s.status == "healthy" for s in services) else "degraded"

    return DiagnosticsResponse(
        timestamp=datetime.utcnow(),
        status=overall_status,
        version=settings.app_version,
        environment=settings.environment,
        services=services,
        recent_errors=list(_recent_errors),
        request_logs=list(_recent_requests)[-50:],
        config={
            "host": settings.host,
            "port": settings.port,
            "debug": settings.debug,
            "cors_origins": settings.cors_origins,
        },
    )

