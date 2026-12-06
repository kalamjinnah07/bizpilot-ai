from functools import lru_cache

from sqlalchemy import Engine, URL, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.settings import settings


class DatabaseConfigurationError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    username = settings.db_readonly_user.strip()
    if not username:
        raise DatabaseConfigurationError("Read-only database credentials are not configured.")

    url = URL.create(
        "mysql+pymysql",
        username=username,
        password=settings.db_readonly_password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        query={"charset": "utf8mb4"},
    )
    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": settings.db_connect_timeout},
    )


def check_database_connection(engine: Engine | None = None) -> bool:
    selected_engine = engine if engine is not None else get_engine()
    try:
        with selected_engine.connect() as connection:
            return connection.execute(text("SELECT 1")).scalar_one() == 1
    except SQLAlchemyError:
        return False
