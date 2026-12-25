from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

SITE_URL = "https://twiggy-genie-ten-pi.vercel.app"
LOCAL_URL = "http://127.0.0.1:8000"


class Settings(BaseSettings):
    """Settings read from environment variables or .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    vercel_env: str = "development"
    openai_api_key: str = ""
    openai_model: str = "gpt-6-luna"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    # An account that strangers cannot lock out by using up the shared daily messages.
    judge_email: str = ""
    # Never taken from the request, or a forged Host header could collect tokens.
    mcp_url: str = ""

    @property
    def is_deployed(self) -> bool:
        return self.vercel_env != "development"

    @property
    def genie_mcp_url(self) -> str:
        site = SITE_URL if self.is_deployed else LOCAL_URL
        return self.mcp_url or f"{site}/mcp"


@lru_cache
def get_settings() -> Settings:
    return Settings()
