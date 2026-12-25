import time
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import models  # noqa: F401
from app.core.auth import (
    create_access_token,
    hash_password,
    verify_access_token,
    verify_password,
)
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app


def _make_client(tmp_path: Path, **setting_overrides) -> TestClient:
    db_url = f"sqlite:///{(tmp_path / 'auth_test.db').as_posix()}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    defaults = dict(
        app_display_name="CareerOS AI",
        api_prefix="/api/v1",
        database_url=db_url,
        cors_origins=("http://localhost:4200",),
        environment="test",
        upload_dir=str(tmp_path / "uploads"),
        chroma_dir=str(tmp_path / "chroma"),
        auth_enabled=False,
        auth_username="admin",
        auth_password_hash="",
        auth_secret_key="",
        auth_token_ttl_hours=24,
    )
    defaults.update(setting_overrides)
    settings = Settings(**defaults)
    app = create_app(settings)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def test_password_hash_and_verify() -> None:
    pw_hash = hash_password("dummy-strong-pass")
    assert verify_password("dummy-strong-pass", pw_hash) is True
    assert verify_password("wrong-pass", pw_hash) is False
    assert verify_password("dummy-strong-pass", "not-a-valid-hash") is False


def test_token_roundtrip_tamper_and_expiry(monkeypatch) -> None:
    token, expires_in = create_access_token(
        username="admin",
        secret_key="test-secret-key",
        ttl_hours=1,
    )
    assert expires_in == 3600
    assert verify_access_token(token=token, secret_key="test-secret-key") == "admin"
    assert verify_access_token(token=token, secret_key="other-secret") is None
    assert verify_access_token(token=token[:-1] + ("A" if token[-1] != "A" else "B"), secret_key="test-secret-key") is None

    future = time.time() + 7200
    monkeypatch.setattr("app.core.auth.time.time", lambda: future)
    assert verify_access_token(token=token, secret_key="test-secret-key") is None


def test_auth_disabled_allows_local_access(tmp_path: Path) -> None:
    client = _make_client(tmp_path, auth_enabled=False)
    assert client.get("/api/v1/health").status_code == 200
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json() == {"auth_enabled": False, "authenticated": True, "username": "local"}
    assert client.get("/api/v1/jobs").status_code == 200


def test_auth_enabled_protects_routes_and_validates_login(tmp_path: Path) -> None:
    pw_hash = hash_password("correct-horse-battery")
    client = _make_client(
        tmp_path,
        auth_enabled=True,
        auth_username="owner",
        auth_password_hash=pw_hash,
        auth_secret_key="dummy-hmac-secret",
    )

    assert client.get("/api/v1/health").status_code == 200
    me_anon = client.get("/api/v1/auth/me")
    assert me_anon.status_code == 200
    assert me_anon.json() == {"auth_enabled": True, "authenticated": False, "username": None}

    for path in (
        "/api/v1/jobs",
        "/api/v1/dashboard/stats",
        "/api/v1/analyzer/resumes",
        "/api/v1/agent/workflows",
    ):
        assert client.get(path).status_code == 401

    bad = client.post("/api/v1/auth/login", json={"username": "owner", "password": "wrong"})
    assert bad.status_code == 401

    ok = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse-battery"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["token_type"] == "bearer"
    assert body["username"] == "owner"

    headers = {"Authorization": f"Bearer {body['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=headers).json() == {
        "auth_enabled": True,
        "authenticated": True,
        "username": "owner",
    }
    assert client.get("/api/v1/jobs", headers=headers).status_code == 200
    assert client.get("/api/v1/dashboard/stats", headers=headers).status_code == 200

    bad_hdr = {"Authorization": f"Bearer {body['access_token']}tampered"}
    assert client.get("/api/v1/jobs", headers=bad_hdr).status_code == 401


def test_auth_enabled_fails_closed_when_misconfigured(tmp_path: Path) -> None:
    client = _make_client(
        tmp_path,
        auth_enabled=True,
        auth_username="admin",
        auth_password_hash="",
        auth_secret_key="",
    )
    assert client.get("/api/v1/jobs").status_code == 503
    login_resp = client.post("/api/v1/auth/login", json={"username": "admin", "password": "x"})
    assert login_resp.status_code == 503
