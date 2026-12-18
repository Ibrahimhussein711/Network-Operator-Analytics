from enum import Enum
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class EnvironmentEnum(str, Enum):
    DEVELOPMENT = "development"
    TESTING = "testing"
    PRODUCTION = "production"

class IngestionSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="P7_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="forbid",
    )

    ENVIRONMENT: EnvironmentEnum = EnvironmentEnum.DEVELOPMENT
    API_TITLE: str = "Project 07 Red Ingestion API"
    API_VERSION: str = "1.0.0"
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    API_KEY_REQUIRED: bool = False
    API_KEY: str = "dev-insecure-test-key"
    MAX_BATCH_SIZE: int = 100
    STORAGE_TYPE: str = "sqlite"
    SQLITE_DB_PATH: str = "data/p7_analytics.db"
    WATCHDOG_AUTO_EVALUATE: bool = True
    WATCHDOG_INTERVAL_SEC: float = 1.0
    DEFAULT_INTERNAL_TIMEOUT_SEC: int = 30
    SYNTHETIC_MODE: bool = True
    TRUSTED_C2_SOURCES: str = ""

    @property
    def trusted_c2_sources_set(self) -> set[str]:
        return {s.strip() for s in self.TRUSTED_C2_SOURCES.split(",") if s.strip()}

    @model_validator(mode="after")
    def enforce_production_security(self) -> "IngestionSettings":
        if self.ENVIRONMENT == EnvironmentEnum.TESTING:
            if "WATCHDOG_AUTO_EVALUATE" not in self.model_fields_set:
                self.WATCHDOG_AUTO_EVALUATE = False
            if "STORAGE_TYPE" not in self.model_fields_set:
                self.STORAGE_TYPE = "memory"

        if self.STORAGE_TYPE.lower() not in {"memory", "sqlite"}:
            raise ValueError("STORAGE_TYPE must be either 'memory' or 'sqlite'.")

        if self.STORAGE_TYPE.lower() == "sqlite" and not self.SQLITE_DB_PATH.strip():
            raise ValueError("SQLITE_DB_PATH must not be empty when STORAGE_TYPE is 'sqlite'.")

        if not (1 <= self.PORT <= 65535):
            raise ValueError("PORT must be between 1 and 65535.")

        if self.MAX_BATCH_SIZE < 1:
            raise ValueError("MAX_BATCH_SIZE must be at least 1.")

        if self.WATCHDOG_INTERVAL_SEC <= 0:
            raise ValueError("WATCHDOG_INTERVAL_SEC must be greater than 0.")

        if self.ENVIRONMENT == EnvironmentEnum.PRODUCTION:
            if not self.API_KEY_REQUIRED:
                raise ValueError("In PRODUCTION, API_KEY_REQUIRED must be set to True.")
            if not self.API_KEY or self.API_KEY == "dev-insecure-test-key":
                raise ValueError(
                    "In PRODUCTION, a secure, non-default P7_API_KEY must be explicitly configured."
                )
        return self

settings = IngestionSettings()
