from decimal import Decimal
from typing import Any

from sqlalchemy import Engine, text

from app.db.connection import get_engine
from app.schemas.sql import SQLQueryResponse
from app.sql.catalog import get_approved_query


def _json_value(value: Any) -> int | str:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, str):
        return value
    raise TypeError("The approved query returned an unsupported value type.")


def execute_approved_query(query_id: str, engine: Engine | None = None) -> SQLQueryResponse:
    query = get_approved_query(query_id)
    selected_engine = engine if engine is not None else get_engine()

    with selected_engine.connect() as connection:
        row = connection.execute(text(query.statement), dict(query.parameters)).mappings().one()

    return SQLQueryResponse(
        query_id=query_id,
        data={str(key): _json_value(value) for key, value in row.items()},
        execution_status="success",
    )
