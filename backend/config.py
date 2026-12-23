from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings read from environment variables or .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    vercel_env: str = "development"

    @property
    def is_deployed(self) -> bool:
        return self.vercel_env != "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()
