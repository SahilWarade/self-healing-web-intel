"""
Application configuration — loads all settings from environment variables.

WHY pydantic-settings: It validates env vars at startup (fail-fast if a key is
missing), provides type coercion, and keeps all config in one place. Every
module imports `settings` from here instead of calling os.getenv() directly.
"""

from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """All application configuration, loaded from .env file or environment."""

    # --- Bright Data ---
    bright_data_api_token: str = ""
    bright_data_collector_id: str = ""

    # --- Google Gemini ---
    gemini_api_key: str = ""

    # --- Database ---
    database_url: str = "sqlite+aiosqlite:///./data.db"

    # --- Application ---
    app_env: str = "development"
    log_level: str = "INFO"

    # --- Target Website ---
    target_url: str = "https://lobste.rs"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
    }


@lru_cache()
def get_settings() -> Settings:
    """Cached settings singleton — loaded once, reused everywhere."""
    return Settings()
