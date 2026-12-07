import logging
import os
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError

from app.api.routes import health as health_route
from app.core.settings import settings
from app.db import connection as db
from app.main import app
from app.sql.catalog import SQL_CATALOG
from app.sql.query_service import execute_approved_query

client = TestClient(app)
SECRET = "s3cr3t-pw-value"


def make_engine(scalar: int = 1) -> MagicMock:
    engine = MagicMock()
    conn = engine.connect.return_value.__enter__.return_value
    conn.execute.return_value.scalar_one.return_value = scalar
    return engine


@pytest.fixture(autouse=True)
def clear_engine_cache():
    db.get_engine.cache_clear()
    yield
    db.get_engine.cache_clear()


def configure(monkeypatch, user: str, password: str) -> None:
    monkeypatch.setattr(settings, "db_readonly_user", user)
    monkeypatch.setattr(settings, "db_readonly_password", SecretStr(password))


def test_status_ok_when_select_one_succeeds() -> None:
    engine = make_engine()
    assert db.get_database_status(engine) == "ok"
    assert str(engine.connect.return_value.__enter__.return_value.execute.call_args.args[0]) == "SELECT 1"


def test_status_unavailable_and_error_not_leaked(caplog) -> None:
    engine = MagicMock()
    engine.connect.side_effect = OperationalError("SELECT 1", {}, Exception(f"pw {SECRET}"))
    with caplog.at_level(logging.DEBUG):
        assert db.get_database_status(engine) == "unavailable"
    assert SECRET not in caplog.text


def test_status_not_configured_without_credentials(monkeypatch) -> None:
    configure(monkeypatch, "", "")
    assert db.get_database_status() == "not_configured"


@pytest.mark.parametrize(("user", "password"), [("ro_user", ""), ("", "x"), ("root", "x"), ("ROOT", "x")])
def test_engine_refuses_missing_or_privileged_credentials(monkeypatch, user, password) -> None:
    configure(monkeypatch, user, password)
    with pytest.raises(db.DatabaseConfigurationError):
        db.get_engine()


def test_engine_is_read_only_and_hides_password(monkeypatch) -> None:
    configure(monkeypatch, "ro_user", SECRET)
    captured = {}
    monkeypatch.setattr(db, "create_engine", lambda url, **kw: captured.update(url=url, **kw))
    db.get_engine()
    assert captured["url"].username == "ro_user"
    assert SECRET not in repr(captured["url"])
    assert SECRET not in repr(settings)
    assert "READ ONLY" in captured["connect_args"]["init_command"]


def test_db_health_endpoint_ok(monkeypatch) -> None:
    monkeypatch.setattr(health_route, "get_database_status", lambda: "ok")
    r = client.get("/api/v1/health/db")
    assert (r.status_code, r.json()) == (200, {"status": "ok"})


@pytest.mark.parametrize("state", ["not_configured", "unavailable"])
def test_db_health_endpoint_503_without_details(monkeypatch, state) -> None:
    monkeypatch.setattr(health_route, "get_database_status", lambda: state)
    r = client.get("/api/v1/health/db")
    assert (r.status_code, r.json()) == (503, {"status": state})


def test_sql_endpoint_reports_not_configured_safely(monkeypatch) -> None:
    configure(monkeypatch, "", "")
    r = client.post("/api/v1/sql/query", json={"query_id": "total_customers"})
    assert r.status_code == 503
    assert r.json()["detail"] == "Read-only database connection is not configured."


live = pytest.mark.skipif(
    not (os.getenv("DB_READONLY_USER") and os.getenv("DB_READONLY_PASSWORD")),
    reason="Read-only database credentials are not available in the environment.",
)


@live
def test_live_select_one() -> None:
    assert db.get_database_status() == "ok"


@live
@pytest.mark.parametrize("query_id", sorted(SQL_CATALOG))
def test_live_approved_queries(query_id: str) -> None:
    assert execute_approved_query(query_id).execution_status == "success"
