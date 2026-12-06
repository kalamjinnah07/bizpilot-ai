from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes import sql as sql_route
from app.db.connection import check_database_connection
from app.main import app
from app.schemas.sql import SQLQueryResponse
from app.sql.catalog import (
    SQL_CATALOG,
    ReadOnlyQueryRejected,
    UnknownQueryIdentifier,
    validate_read_only_select,
)
from app.sql.query_service import execute_approved_query

client = TestClient(app)


def make_engine(row: dict[str, object]) -> tuple[MagicMock, MagicMock]:
    engine = MagicMock()
    connection = MagicMock()
    engine.connect.return_value.__enter__.return_value = connection
    result = MagicMock()
    result.mappings.return_value.one.return_value = row
    connection.execute.return_value = result
    return engine, connection


@pytest.mark.parametrize(
    ("query_id", "row", "expected"),
    [
        ("total_customers", {"total_customers": 12}, {"total_customers": 12}),
        (
            "pending_invoices",
            {"pending_invoice_count": 3, "pending_invoice_amount": Decimal("99.50")},
            {"pending_invoice_count": 3, "pending_invoice_amount": "99.50"},
        ),
        (
            "overdue_invoices",
            {"overdue_invoice_count": 2, "overdue_invoice_amount": Decimal("50.00")},
            {"overdue_invoice_count": 2, "overdue_invoice_amount": "50.00"},
        ),
        ("completed_tasks", {"completed_task_count": 5}, {"completed_task_count": 5}),
        ("pending_tasks", {"pending_task_count": 7}, {"pending_task_count": 7}),
    ],
)
def test_execute_approved_query_uses_fixed_select(
    query_id: str,
    row: dict[str, object],
    expected: dict[str, int | str],
) -> None:
    engine, connection = make_engine(row)

    response = execute_approved_query(query_id, engine)

    assert response.model_dump() == {
        "query_id": query_id,
        "data": expected,
        "execution_status": "success",
    }
    statement, parameters = connection.execute.call_args.args
    assert str(statement).lstrip().upper().startswith("SELECT")
    assert parameters == dict(SQL_CATALOG[query_id].parameters)


def test_unknown_query_is_rejected_without_connecting() -> None:
    engine = MagicMock()

    with pytest.raises(UnknownQueryIdentifier):
        execute_approved_query("unknown_query", engine)

    engine.connect.assert_not_called()


def test_catalog_filters_use_existing_business_statuses() -> None:
    assert dict(SQL_CATALOG["pending_invoices"].parameters) == {"pending_status": "pending"}
    assert "paid_at IS NULL" in SQL_CATALOG["pending_invoices"].statement

    overdue = SQL_CATALOG["overdue_invoices"]
    assert set(overdue.parameters.values()) == {"draft", "pending", "overdue"}
    assert "paid_at IS NULL" in overdue.statement
    assert "due_date < CURRENT_DATE()" in overdue.statement

    assert dict(SQL_CATALOG["completed_tasks"].parameters) == {
        "completed_status": "completed"
    }
    assert set(SQL_CATALOG["pending_tasks"].parameters.values()) == {
        "todo",
        "in_progress",
    }


@pytest.mark.parametrize(
    ("query_id", "row"),
    [
        ("total_customers", {"total_customers": 0}),
        (
            "pending_invoices",
            {"pending_invoice_count": 0, "pending_invoice_amount": "0"},
        ),
        (
            "overdue_invoices",
            {"overdue_invoice_count": 0, "overdue_invoice_amount": "0"},
        ),
        ("completed_tasks", {"completed_task_count": 0}),
        ("pending_tasks", {"pending_task_count": 0}),
    ],
)
def test_aggregate_queries_return_zero_for_empty_tables(
    query_id: str,
    row: dict[str, object],
) -> None:
    engine, _ = make_engine(row)

    response = execute_approved_query(query_id, engine)

    assert response.data == row


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE customers SET name = 'x'",
        "SELECT id FROM customers; DELETE FROM customers",
        "SELECT id INTO OUTFILE '/tmp/export' FROM customers",
        "SELECT id FROM customers FOR UPDATE",
    ],
)
def test_non_read_only_statements_are_rejected(statement: str) -> None:
    with pytest.raises(ReadOnlyQueryRejected):
        validate_read_only_select(statement)


def test_database_health_check_uses_select_one() -> None:
    engine, connection = make_engine({})
    connection.execute.return_value.scalar_one.return_value = 1

    assert check_database_connection(engine) is True
    assert str(connection.execute.call_args.args[0]) == "SELECT 1"


def test_database_health_check_reports_unavailable_connection() -> None:
    engine, connection = make_engine({})
    connection.execute.side_effect = SQLAlchemyError("connection failed")

    assert check_database_connection(engine) is False


def test_sql_endpoint_returns_structured_result(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        sql_route,
        "execute_approved_query",
        lambda query_id: SQLQueryResponse(
            query_id=query_id,
            data={"total_customers": 12},
            execution_status="success",
        ),
    )

    response = client.post("/api/v1/sql/query", json={"query_id": "total_customers"})

    assert response.status_code == 200
    assert response.json() == {
        "query_id": "total_customers",
        "data": {"total_customers": 12},
        "execution_status": "success",
    }


def test_sql_endpoint_rejects_unknown_identifier() -> None:
    response = client.post("/api/v1/sql/query", json={"query_id": "unknown_query"})

    assert response.status_code == 400
    assert response.json()["detail"] == "Unknown approved query identifier."


def test_sql_endpoint_rejects_sql_text_in_request() -> None:
    response = client.post(
        "/api/v1/sql/query",
        json={"query_id": "total_customers", "sql": "DROP TABLE customers"},
    )

    assert response.status_code == 422


def test_sql_endpoint_does_not_expose_database_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_query(_query_id: str) -> SQLQueryResponse:
        raise SQLAlchemyError("mysql+pymysql://private:secret@localhost/bizpilot_ai")

    monkeypatch.setattr(sql_route, "execute_approved_query", fail_query)

    response = client.post("/api/v1/sql/query", json={"query_id": "total_customers"})

    assert response.status_code == 503
    assert "secret" not in response.text
    assert "private" not in response.text
