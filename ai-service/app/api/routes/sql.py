import logging

from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.db.connection import DatabaseConfigurationError
from app.schemas.sql import SQLQueryRequest, SQLQueryResponse
from app.sql.catalog import UnknownQueryIdentifier
from app.sql.query_service import execute_approved_query

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sql", tags=["sql"])


@router.post("/query", response_model=SQLQueryResponse)
def run_sql_query(request: SQLQueryRequest) -> SQLQueryResponse:
    try:
        return execute_approved_query(request.query_id)
    except UnknownQueryIdentifier:
        raise HTTPException(
            status_code=400,
            detail="Unknown approved query identifier.",
        ) from None
    except DatabaseConfigurationError:
        raise HTTPException(
            status_code=503,
            detail="Read-only database connection is not configured.",
        ) from None
    except SQLAlchemyError as error:
        logger.error("SQL intelligence query failed (%s)", type(error).__name__)
        raise HTTPException(
            status_code=503,
            detail="Database query is unavailable.",
        ) from None
