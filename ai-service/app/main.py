import uvicorn
from fastapi import FastAPI

from app.api.body_limit import BodySizeLimitMiddleware
from app.api.routes.documents import router as documents_router
from app.api.routes.health import router as health_router
from app.api.routes.rag import router as rag_router
from app.api.routes.sql import router as sql_router
from app.core.settings import settings

app = FastAPI(title=settings.service_name)
app.include_router(health_router)
app.include_router(health_router, prefix="/api/v1")
app.include_router(sql_router, prefix="/api/v1")
app.include_router(documents_router, prefix="/api/v1")
app.include_router(rag_router, prefix="/api/v1")
# Allow multipart framing overhead on top of the file limit; the service enforces the exact file size.
app.add_middleware(
    BodySizeLimitMiddleware,
    path="/api/v1/documents",
    max_bytes=settings.rag_max_upload_bytes + 64 * 1024,
)


if __name__ == "__main__":
    uvicorn.run(
        app,
        host=settings.service_host,
        port=settings.service_port,
        log_level=settings.log_level,
    )
