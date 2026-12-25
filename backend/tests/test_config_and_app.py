from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR, Settings, build_settings
from app.main import create_app


def test_build_settings_uses_env_overrides(monkeypatch, tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_DISPLAY_NAME=Custom Workspace\n"
        "API_PREFIX=api/v2/\n"
        "CORS_ORIGINS=http://localhost:4200, https://example.test\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("APP_DISPLAY_NAME", raising=False)
    monkeypatch.delenv("API_PREFIX", raising=False)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "test")

    settings = build_settings(env_file=env_file)

    assert settings.app_display_name == "Custom Workspace"
    assert settings.api_prefix == "/api/v2"
    assert settings.cors_origins == ("http://localhost:4200", "https://example.test")
    assert settings.environment == "test"


def test_build_settings_env_var_takes_precedence_over_env_file(monkeypatch, tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("APP_DISPLAY_NAME=From File\n", encoding="utf-8")
    monkeypatch.setenv("APP_DISPLAY_NAME", "From Environment")

    settings = build_settings(env_file=env_file)

    assert settings.app_display_name == "From Environment"


def test_relative_sqlite_url_resolves_under_backend_dir(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./data/test_local.db")
    settings = build_settings(env_file=tmp_path / "missing.env")

    expected = f"sqlite:///{(BACKEND_DIR / 'data' / 'test_local.db').resolve().as_posix()}"
    assert settings.database_url == expected


def test_build_settings_module2_defaults_and_hides_api_key_in_repr(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv("UPLOAD_DIR", raising=False)
    monkeypatch.delenv("CHROMA_DIR", raising=False)
    monkeypatch.delenv("MAX_UPLOAD_SIZE_MB", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.setenv("LLM_API_KEY", "dummy-secret-value-123")
    monkeypatch.setenv("UPLOAD_DIR", "./data/custom_uploads")
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "10")

    settings = build_settings(env_file=tmp_path / "missing.env")

    assert settings.upload_dir == str((BACKEND_DIR / "data" / "custom_uploads").resolve())
    assert settings.max_upload_size_mb == 10
    assert settings.llm_provider == "gemini"
    assert settings.llm_api_key == "dummy-secret-value-123"
    assert "dummy-secret-value-123" not in repr(settings)


def test_create_app_uses_settings_display_name_and_openapi_prefix() -> None:
    settings = Settings(
        app_display_name="Demo Career Workspace",
        api_prefix="/api/v1",
        database_url="sqlite:///:memory:",
        cors_origins=("http://localhost:4200",),
        environment="test",
    )
    app = create_app(settings=settings)
    client = TestClient(app)

    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    assert response.json()["info"]["title"] == "Demo Career Workspace"
