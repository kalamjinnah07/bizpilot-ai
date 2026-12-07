import logging
from functools import lru_cache
from typing import Literal

from sqlalchemy import Engine, URL, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.settings import settings


logger = logging.getLogger(__name__)

DatabaseStatus = Literal["ok", "not_configured", "unavailable"]
FORBIDDEN_DB_USERS = frozenset({"root"})


class DatabaseConfigurationError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    username = settings.db_readonly_user.strip()
    password = settings.db_readonly_password.get_secret_value()
    if not username or not password:
        raise DatabaseConfigurationError("Read-only database credentials are not configured.")
    if username.lower() in FORBIDDEN_DB_USERS:
        raise DatabaseConfigurationError("The AI service must not use a privileged database account.")

    url = URL.create(
        "mysql+pymysql",
        username=username,
        password=password,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        query={"charset": "utf8mb4"},
    )
    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": settings.db_connect_timeout,
            "init_command": "SET SESSION TRANSACTION READ ONLY",
        },
    )


def get_database_status(engine: Engine | None = None) -> DatabaseStatus:
    """Run SELECT 1 and classify the outcome without exposing driver errors."""
    try:
        selected_engine = engine if engine is not None else get_engine()
    except DatabaseConfigurationError:
        return "not_configured"
    try:
        with selected_engine.connect() as connection:
            ok = connection.execute(text("SELECT 1")).scalar_one() == 1
        return "ok" if ok else "unavailable"
    except SQLAlchemyError as error:
        logger.error("Database connectivity check failed (%s)", type(error).__name__)
        return "unavailable"


def check_database_connection(engine: Engine | None = None) -> bool:
    return get_database_status(engine) == "ok"
