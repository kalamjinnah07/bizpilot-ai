import uvicorn
from fastapi import FastAPI

from app.api.routes.health import router as health_router
from app.api.routes.sql import router as sql_router
from app.core.settings import settings

app = FastAPI(title=settings.service_name)
app.include_router(health_router)
app.include_router(health_router, prefix="/api/v1")
app.include_router(sql_router, prefix="/api/v1")


if __name__ == "__main__":
    uvicorn.run(
        app,
        host=settings.service_host,
        port=settings.service_port,
        log_level=settings.log_level,
    )
