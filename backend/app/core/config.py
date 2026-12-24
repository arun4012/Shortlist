from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path
from typing import Tuple

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _load_env_file(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from a local .env file without overriding env vars."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _resolve_database_url(raw_url: str) -> str:
    if raw_url.startswith("sqlite:///./"):
        relative = raw_url[len("sqlite:///./"):]
        absolute = (BACKEND_DIR / relative).resolve()
        return f"sqlite:///{absolute.as_posix()}"
    return raw_url


def _parse_origins(raw_origins: str) -> Tuple[str, ...]:
    return tuple(origin.strip() for origin in raw_origins.split(",") if origin.strip())


@dataclass(frozen=True)
class Settings:
    """Application settings. Display name is intentionally kept in this single place."""

    app_display_name: str
    api_prefix: str
    database_url: str
    cors_origins: Tuple[str, ...]
    environment: str


def build_settings(env_file: Path = BACKEND_DIR / ".env") -> Settings:
    _load_env_file(env_file)
    default_db_url = f"sqlite:///{(BACKEND_DIR / 'data' / 'app.db').as_posix()}"
    raw_db_url = os.getenv("DATABASE_URL", default_db_url).strip() or default_db_url
    raw_api_prefix = os.getenv("API_PREFIX", "/api/v1").strip() or "/api/v1"
    if not raw_api_prefix.startswith("/"):
        raw_api_prefix = f"/{raw_api_prefix}"
    return Settings(
        app_display_name=os.getenv("APP_DISPLAY_NAME", "CareerOS AI").strip() or "CareerOS AI",
        api_prefix=raw_api_prefix.rstrip("/"),
        database_url=_resolve_database_url(raw_db_url),
        cors_origins=_parse_origins(os.getenv("CORS_ORIGINS", "http://localhost:4200")),
        environment=os.getenv("ENVIRONMENT", "development").strip() or "development",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return build_settings()
