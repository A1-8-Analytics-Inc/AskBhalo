from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://askbhalo:askbhalo@localhost:5432/askbhalo"
    test_database_url: str = "postgresql+psycopg://askbhalo:askbhalo@localhost:5432/askbhalo_test"
    raw_storage_path: Path = Path("./storage")
    raw_storage_backend: str = "filesystem"

    ieso_demand_base_url: str = "https://reports-public.ieso.ca/public/Demand"
    http_timeout_seconds: float = 60.0
    http_user_agent: str = "AskBhalo/0.1 (data-product-platform)"

    data_product_version: str = "1.0.0"
    pipeline_version: str = "0.1.0"
    freshness_target_hours: int = 36

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001"

    # Development credentials only. Replace with Account → Subscription later.
    dev_api_key_free: str = "askbhalo_dev_free"
    dev_api_key_paid: str = "askbhalo_dev_paid"
    dev_api_key_admin: str = "askbhalo_dev_admin"
    admin_docs_require_auth: bool = False

    log_level: str = "INFO"
    log_format: str = "console"

    product_slug: str = "energy.ontario.electricity_demand"
    publisher_slug: str = "ieso"
    source_dataset_slug: str = "hourly_ontario_market_demand"
    geography_bhalo_id: str = "bhalo:geo:ca:on"

    @field_validator("database_url", "test_database_url", mode="before")
    @classmethod
    def _normalize_psycopg_url(cls, value: object) -> object:
        """Render/Vercel often inject postgresql://; SQLAlchemy needs the psycopg driver."""
        if isinstance(value, str) and value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value.removeprefix("postgresql://")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.api_cors_origins.split(",") if item.strip()]

    @property
    def database_name(self) -> str:
        from sqlalchemy.engine.url import make_url

        return make_url(self.database_url).database or ""

    @property
    def database_host(self) -> str:
        from sqlalchemy.engine.url import make_url

        return make_url(self.database_url).host or ""

    @property
    def uses_test_database(self) -> bool:
        return self.database_name == "askbhalo_test"


@lru_cache
def get_settings() -> Settings:
    return Settings()
