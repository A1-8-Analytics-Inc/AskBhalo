import os
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _derive_test_database_url() -> str:
    from sqlalchemy.engine.url import make_url

    from data_platform.config import Settings, get_settings

    get_settings.cache_clear()
    base = Settings()
    url = make_url(base.database_url)
    if url.host in {"localhost", "::1", None}:
        url = url.set(host="127.0.0.1")
    if url.database != "askbhalo_test":
        url = url.set(database="askbhalo_test")
    return url.render_as_string(hide_password=False)


def pytest_configure(config):
    """Force pytest onto the isolated test database before Settings is cached."""
    os.environ["DATABASE_URL"] = _derive_test_database_url()
    from data_platform.config import get_settings

    get_settings.cache_clear()


def isolated_database_url() -> str:
    return os.environ.get("DATABASE_URL") or _derive_test_database_url()


def read_fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()
