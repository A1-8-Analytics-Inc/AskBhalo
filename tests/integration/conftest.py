from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine.url import make_url

from data_platform.config import Settings, get_settings
from data_platform.db import get_engine, reset_engine
from data_platform.models import Base
from tests.conftest import isolated_database_url


def _admin_url(database_url: str) -> str:
    url = make_url(database_url)
    return url.set(database="postgres").render_as_string(hide_password=False)


def ensure_test_database(database_url: str | None = None) -> None:
    database_url = database_url or isolated_database_url()
    url = make_url(database_url)
    dbname = url.database
    admin = create_engine(_admin_url(database_url), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": dbname}).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{dbname}"'))
    admin.dispose()


def postgres_available() -> bool:
    try:
        url = isolated_database_url()
        ensure_test_database(url)
        engine = create_engine(url, connect_args={"connect_timeout": 2})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def test_settings():
    get_settings.cache_clear()
    return Settings(database_url=isolated_database_url())


@pytest.fixture(scope="session", autouse=True)
def isolated_engine(test_settings):
    if not postgres_available():
        yield None
        return
    ensure_test_database(test_settings.database_url)
    reset_engine()
    get_settings.cache_clear()
    engine = get_engine(test_settings)
    dbname = make_url(test_settings.database_url).database
    if dbname != "askbhalo_test":
        raise RuntimeError(f"Refusing to rebuild schema on non-test database {dbname}")
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
        conn.execute(text("GRANT ALL ON SCHEMA public TO CURRENT_USER"))
        conn.execute(text("GRANT ALL ON SCHEMA public TO public"))
    Base.metadata.create_all(engine)
    yield engine
    reset_engine()
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def clean_test_db(isolated_engine):
    if isolated_engine is None:
        yield
        return
    with isolated_engine.begin() as conn:
        tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
        if tables:
            conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    yield


def current_database_name(engine) -> str:
    with engine.connect() as conn:
        return conn.execute(text("SELECT current_database()")).scalar_one()
