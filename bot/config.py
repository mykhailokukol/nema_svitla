from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """App settings read from environment variables (injected by docker compose from .env)."""

    bot_token: SecretStr
    log_level: str = "INFO"
    database_path: Path = Path("/data/bot.sqlite3")
