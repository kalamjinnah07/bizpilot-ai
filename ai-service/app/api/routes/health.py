from fastapi import APIRouter, Response

from app.core.settings import settings
from app.db.connection import get_database_status
from app.schemas.health import DatabaseHealthResponse, HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", service=settings.service_name)


@router.get("/health/db", response_model=DatabaseHealthResponse)
def database_health(response: Response) -> DatabaseHealthResponse:
    database_status = get_database_status()
    if database_status != "ok":
        response.status_code = 503
    return DatabaseHealthResponse(status=database_status)
