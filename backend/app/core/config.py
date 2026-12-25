from dataclasses import dataclass, field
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
    if raw_url.startswith("postgres://"):
        # SQLAlchemy 2.0 expects the canonical postgresql:// scheme.
        return "postgresql://" + raw_url[len("postgres://"):]
    if raw_url.startswith("sqlite:///./"):
        relative = raw_url[len("sqlite:///./"):]
        absolute = (BACKEND_DIR / relative).resolve()
        return f"sqlite:///{absolute.as_posix()}"
    return raw_url


def _resolve_local_dir(raw_path: str) -> str:
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        return str((BACKEND_DIR / candidate).resolve())
    return str(candidate.resolve())


def _parse_origins(raw_origins: str) -> Tuple[str, ...]:
    return tuple(origin.strip() for origin in raw_origins.split(",") if origin.strip())


def _parse_positive_int(raw_value: str, default: int) -> int:
    try:
        parsed = int(raw_value.strip())
        return parsed if parsed > 0 else default
    except (ValueError, AttributeError):
        return default


def _parse_bool(raw_value: str, default: bool = False) -> bool:
    if raw_value is None:
        return default
    lowered = raw_value.strip().lower()
    if lowered in ("1", "true", "yes", "on"):
        return True
    if lowered in ("0", "false", "no", "off"):
        return False
    return default


@dataclass(frozen=True)
class Settings:
    """Application settings. Display name is intentionally kept in this single place."""

    app_display_name: str
    api_prefix: str
    database_url: str
    cors_origins: Tuple[str, ...]
    environment: str
    upload_dir: str = str((BACKEND_DIR / "data" / "uploads").resolve())
    max_upload_size_mb: int = 5
    chroma_dir: str = str((BACKEND_DIR / "data" / "chroma").resolve())
    llm_provider: str = "gemini"
    llm_api_key: str = field(default="", repr=False)
    llm_model: str = "gemini-3.5-flash-lite"
    embedding_provider: str = "local"
    embedding_model: str = "all-MiniLM-L6-v2"
    gemini_embedding_model: str = "models/gemini-embedding-001"
    agent_max_retries: int = 2
    auth_enabled: bool = False
    auth_username: str = "admin"
    auth_password_hash: str = field(default="", repr=False)
    auth_secret_key: str = field(default="", repr=False)
    auth_token_ttl_hours: int = 24
    langfuse_enabled: bool = False
    langfuse_public_key: str = field(default="", repr=False)
    langfuse_secret_key: str = field(default="", repr=False)
    langfuse_host: str = "https://cloud.langfuse.com"


def build_settings(env_file: Path = BACKEND_DIR / ".env") -> Settings:
    _load_env_file(env_file)
    default_db_url = f"sqlite:///{(BACKEND_DIR / 'data' / 'app.db').as_posix()}"
    raw_db_url = os.getenv("DATABASE_URL", default_db_url).strip() or default_db_url
    raw_api_prefix = os.getenv("API_PREFIX", "/api/v1").strip() or "/api/v1"
    if not raw_api_prefix.startswith("/"):
        raw_api_prefix = f"/{raw_api_prefix}"

    default_upload_dir = str((BACKEND_DIR / "data" / "uploads").resolve())
    raw_upload_dir = os.getenv("UPLOAD_DIR", default_upload_dir).strip() or default_upload_dir

    default_chroma_dir = str((BACKEND_DIR / "data" / "chroma").resolve())
    raw_chroma_dir = os.getenv("CHROMA_DIR", default_chroma_dir).strip() or default_chroma_dir

    return Settings(
        app_display_name=os.getenv("APP_DISPLAY_NAME", "Shortlist").strip() or "Shortlist",
        api_prefix=raw_api_prefix.rstrip("/"),
        database_url=_resolve_database_url(raw_db_url),
        cors_origins=_parse_origins(os.getenv("CORS_ORIGINS", "http://localhost:4200")),
        environment=os.getenv("ENVIRONMENT", "development").strip() or "development",
        upload_dir=_resolve_local_dir(raw_upload_dir),
        max_upload_size_mb=_parse_positive_int(os.getenv("MAX_UPLOAD_SIZE_MB", "5"), 5),
        chroma_dir=_resolve_local_dir(raw_chroma_dir),
        llm_provider=(os.getenv("LLM_PROVIDER", "gemini").strip() or "gemini").lower(),
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_model=os.getenv("LLM_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite",
        embedding_provider=(
            os.getenv("EMBEDDING_PROVIDER", "local").strip() or "local"
        ).lower(),
        embedding_model=(
            os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2").strip() or "all-MiniLM-L6-v2"
        ),
        gemini_embedding_model=(
            os.getenv("GEMINI_EMBEDDING_MODEL", "models/gemini-embedding-001").strip()
            or "models/gemini-embedding-001"
        ),
        agent_max_retries=_parse_positive_int(os.getenv("AGENT_MAX_RETRIES", "2"), 2),
        auth_enabled=_parse_bool(os.getenv("AUTH_ENABLED", "false"), False),
        auth_username=os.getenv("AUTH_USERNAME", "admin").strip() or "admin",
        auth_password_hash=os.getenv("AUTH_PASSWORD_HASH", "").strip(),
        auth_secret_key=os.getenv("AUTH_SECRET_KEY", "").strip(),
        auth_token_ttl_hours=_parse_positive_int(os.getenv("AUTH_TOKEN_TTL_HOURS", "24"), 24),
        langfuse_enabled=_parse_bool(os.getenv("LANGFUSE_ENABLED", "false"), False),
        langfuse_public_key=os.getenv("LANGFUSE_PUBLIC_KEY", "").strip(),
        langfuse_secret_key=os.getenv("LANGFUSE_SECRET_KEY", "").strip(),
        langfuse_host=(
            os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com").strip()
            or "https://cloud.langfuse.com"
        ),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return build_settings()
