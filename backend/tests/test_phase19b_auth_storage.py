"""
Phase 19B tests: Argon2id auth, HS256 JWTs, HttpOnly refresh token rotation,
CSRF protection, PostgreSQL-backed rate limiting, production X-User-ID rejection,
and Azure Blob Storage resume upload/download/deletion (mocked).
"""

from datetime import datetime, timedelta, timezone
from io import BytesIO
from unittest.mock import MagicMock, patch

import fitz  # PyMuPDF
import jwt
import pytest

from app.config import settings
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.services import auth_service
from app.services.storage_service import AzureBlobResumeStorage


def _make_pdf_bytes(text: str = "Python FastAPI PostgreSQL Docker Developer") -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def prod_env(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "JWT_SECRET", "test-production-jwt-secret-32-chars-min")
    monkeypatch.setattr(settings, "COOKIE_SECURE", False)  # TestClient runs over HTTP
    monkeypatch.setattr(settings, "COOKIE_SAMESITE", "lax")
    yield


def test_register_hashes_password_with_argon2id(pg_client, pg_db):
    res = pg_client.post(
        "/auth/register",
        json={
            "name": "Alice Student",
            "email": "alice.auth@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "alice.auth@example.com"
    assert body["access_token"]
    assert body["csrf_token"]
    assert settings.REFRESH_COOKIE_NAME in res.cookies
    assert settings.CSRF_COOKIE_NAME in res.cookies

    user = pg_db.query(User).filter(User.email == "alice.auth@example.com").first()
    assert user is not None
    assert user.password_hash is not None
    assert user.password_hash.startswith("$argon2id$")
    assert "StrongPassword123!" not in user.password_hash


def test_login_success_and_failure(pg_client):
    reg = pg_client.post(
        "/auth/register",
        json={
            "name": "Bob Student",
            "email": "bob.auth@example.com",
            "password": "BobPassword123!",
        },
    )
    assert reg.status_code == 201

    bad_pw = pg_client.post(
        "/auth/login",
        json={"email": "bob.auth@example.com", "password": "WrongPassword!"},
    )
    assert bad_pw.status_code == 401

    missing_user = pg_client.post(
        "/auth/login",
        json={"email": "nobody@example.com", "password": "BobPassword123!"},
    )
    assert missing_user.status_code == 401

    ok = pg_client.post(
        "/auth/login",
        json={"email": "bob.auth@example.com", "password": "BobPassword123!"},
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["access_token"]
    assert data["csrf_token"]
    assert settings.REFRESH_COOKIE_NAME in ok.cookies


def test_jwt_signature_expiration_and_type_validation(pg_client):
    reg = pg_client.post(
        "/auth/register",
        json={
            "name": "Carol Student",
            "email": "carol.auth@example.com",
            "password": "CarolPassword123!",
        },
    )
    assert reg.status_code == 201
    uid = reg.json()["id"]
    token = reg.json()["access_token"]

    # Valid Bearer token works
    ok = pg_client.get(f"/users/{uid}", headers={"Authorization": f"Bearer {token}"})
    assert ok.status_code == 200

    # Tampered signature fails
    bad_sig = token[:-4] + "abcd"
    r_bad = pg_client.get(f"/users/{uid}", headers={"Authorization": f"Bearer {bad_sig}"})
    assert r_bad.status_code == 401

    # Expired token fails
    expired_payload = {
        "sub": str(uid),
        "type": "access",
        "iat": int((datetime.now(timezone.utc) - timedelta(minutes=30)).timestamp()),
        "exp": int((datetime.now(timezone.utc) - timedelta(minutes=1)).timestamp()),
    }
    expired_token = jwt.encode(
        expired_payload, auth_service._get_jwt_secret(), algorithm=settings.JWT_ALGORITHM
    )
    r_exp = pg_client.get(f"/users/{uid}", headers={"Authorization": f"Bearer {expired_token}"})
    assert r_exp.status_code == 401

    # Refresh token rejected as Bearer access token
    refresh_cookie = reg.cookies.get(settings.REFRESH_COOKIE_NAME)
    r_wrong_type = pg_client.get(
        f"/users/{uid}", headers={"Authorization": f"Bearer {refresh_cookie}"}
    )
    assert r_wrong_type.status_code == 401


def test_refresh_token_rotation_and_reuse_revokes_family(pg_client, pg_db):
    reg = pg_client.post(
        "/auth/register",
        json={
            "name": "Dave Student",
            "email": "dave.auth@example.com",
            "password": "DavePassword123!",
        },
    )
    assert reg.status_code == 201
    old_refresh = reg.cookies.get(settings.REFRESH_COOKIE_NAME)
    old_csrf = reg.json()["csrf_token"]

    # Rotate once
    ref1 = pg_client.post(
        "/auth/refresh",
        headers={"X-CSRF-Token": old_csrf},
    )
    assert ref1.status_code == 200
    new_refresh = ref1.cookies.get(settings.REFRESH_COOKIE_NAME)
    new_csrf = ref1.json()["csrf_token"]
    assert new_refresh and new_refresh != old_refresh

    # Replay old refresh token -> 401 + family revoked
    pg_client.cookies.set(settings.REFRESH_COOKIE_NAME, old_refresh)
    pg_client.cookies.set(settings.CSRF_COOKIE_NAME, old_csrf)
    replay = pg_client.post(
        "/auth/refresh",
        headers={"X-CSRF-Token": old_csrf},
    )
    assert replay.status_code == 401

    # Even the previously valid new_refresh token must now be revoked
    pg_client.cookies.set(settings.REFRESH_COOKIE_NAME, new_refresh)
    pg_client.cookies.set(settings.CSRF_COOKIE_NAME, new_csrf)
    after_reuse = pg_client.post(
        "/auth/refresh",
        headers={"X-CSRF-Token": new_csrf},
    )
    assert after_reuse.status_code == 401

    uid = reg.json()["id"]
    active = (
        pg_db.query(RefreshToken)
        .filter(RefreshToken.user_id == uid, RefreshToken.revoked_at.is_(None))
        .count()
    )
    assert active == 0


def test_logout_revokes_refresh_token(pg_client):
    reg = pg_client.post(
        "/auth/register",
        json={
            "name": "Eve Student",
            "email": "eve.auth@example.com",
            "password": "EvePassword123!",
        },
    )
    assert reg.status_code == 201
    refresh_cookie = reg.cookies.get(settings.REFRESH_COOKIE_NAME)
    csrf = reg.json()["csrf_token"]

    out = pg_client.post("/auth/logout", headers={"X-CSRF-Token": csrf})
    assert out.status_code == 200

    # Re-presenting the logged-out refresh cookie fails
    pg_client.cookies.set(settings.REFRESH_COOKIE_NAME, refresh_cookie)
    pg_client.cookies.set(settings.CSRF_COOKIE_NAME, csrf)
    ref = pg_client.post("/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert ref.status_code == 401


def test_csrf_protection_enforced_on_refresh_and_logout(pg_client):
    reg = pg_client.post(
        "/auth/register",
        json={
            "name": "Frank Student",
            "email": "frank.auth@example.com",
            "password": "FrankPassword123!",
        },
    )
    assert reg.status_code == 201
    csrf = reg.json()["csrf_token"]

    # Missing CSRF header -> 403
    assert pg_client.post("/auth/refresh").status_code == 403
    assert pg_client.post("/auth/logout").status_code == 403

    # Mismatched CSRF header -> 403
    assert (
        pg_client.post("/auth/refresh", headers={"X-CSRF-Token": "wrong-token"}).status_code
        == 403
    )

    # Untrusted Origin -> 403
    assert (
        pg_client.post(
            "/auth/refresh",
            headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example.com"},
        ).status_code
        == 403
    )


def test_login_rate_limiting(pg_client, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_MAX_ATTEMPTS", 3)
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_WINDOW_SECONDS", 60)

    pg_client.post(
        "/auth/register",
        json={
            "name": "Grace Student",
            "email": "grace.auth@example.com",
            "password": "GracePassword123!",
        },
    )

    for _ in range(3):
        r = pg_client.post(
            "/auth/login",
            json={"email": "grace.auth@example.com", "password": "WrongPassword!"},
        )
        assert r.status_code == 401

    limited = pg_client.post(
        "/auth/login",
        json={"email": "grace.auth@example.com", "password": "GracePassword123!"},
    )
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers


def test_production_rejects_x_user_id_and_allows_bearer_jwt(pg_client, prod_env):
    reg = pg_client.post(
        "/auth/register",
        json={
            "name": "Heidi Prod",
            "email": "heidi.prod@example.com",
            "password": "HeidiPassword123!",
        },
    )
    assert reg.status_code == 201
    uid = reg.json()["id"]
    token = reg.json()["access_token"]

    # X-User-ID is completely rejected in production
    r_dev = pg_client.get(f"/users/{uid}", headers={"X-User-ID": str(uid)})
    assert r_dev.status_code == 401

    # Bearer JWT succeeds
    r_jwt = pg_client.get(f"/users/{uid}", headers={"Authorization": f"Bearer {token}"})
    assert r_jwt.status_code == 200


def test_dev_compatibility_x_user_id_still_works_in_non_prod(pg_client):
    res = pg_client.post(
        "/users",
        json={"name": "Dev Legacy User", "email": "dev.legacy@example.com"},
    )
    assert res.status_code == 201
    uid = res.json()["id"]

    ok = pg_client.get(f"/users/{uid}", headers={"X-User-ID": str(uid)})
    assert ok.status_code == 200


def test_ownership_isolation_with_bearer_jwt(pg_client, prod_env):
    u1 = pg_client.post(
        "/auth/register",
        json={"name": "User One", "email": "u1.iso@example.com", "password": "Password123!"},
    ).json()
    u2 = pg_client.post(
        "/auth/register",
        json={"name": "User Two", "email": "u2.iso@example.com", "password": "Password123!"},
    ).json()

    r = pg_client.get(
        f"/users/{u2['id']}",
        headers={"Authorization": f"Bearer {u1['access_token']}"},
    )
    assert r.status_code == 403


def test_azure_blob_resume_upload_download_and_delete(pg_client, prod_env):
    u1 = pg_client.post(
        "/auth/register",
        json={"name": "Blob Owner", "email": "blob.owner@example.com", "password": "Password123!"},
    ).json()
    u2 = pg_client.post(
        "/auth/register",
        json={"name": "Blob Other", "email": "blob.other@example.com", "password": "Password123!"},
    ).json()

    stored_blobs: dict[str, bytes] = {}

    class FakeBlobClient:
        def __init__(self, name: str):
            self.name = name

        def upload_blob(self, data, overwrite=True, content_settings=None):
            stored_blobs[self.name] = data

        def download_blob(self):
            if self.name not in stored_blobs:
                from azure.core.exceptions import ResourceNotFoundError
                raise ResourceNotFoundError("not found")
            downloader = MagicMock()
            downloader.readall.return_value = stored_blobs[self.name]
            return downloader

        def delete_blob(self):
            stored_blobs.pop(self.name, None)

    fake_container = MagicMock()
    fake_container.get_blob_client.side_effect = lambda name: FakeBlobClient(name)
    fake_service = MagicMock()
    fake_service.get_container_client.return_value = fake_container

    with patch("azure.storage.blob.BlobServiceClient.from_connection_string", return_value=fake_service):
        storage = AzureBlobResumeStorage("UseDevelopmentStorage=true", "resumes")
        with patch("app.services.resume_service.get_resume_storage", return_value=storage), patch(
            "app.routers.resumes.get_resume_storage", return_value=storage
        ):
            pdf_bytes = _make_pdf_bytes()
            up = pg_client.post(
                "/resumes/",
                data={"user_id": str(u1["id"])},
                files={"file": ("resume.pdf", BytesIO(pdf_bytes), "application/pdf")},
                headers={"Authorization": f"Bearer {u1['access_token']}"},
            )
            assert up.status_code == 201
            resume_id = up.json()["id"]
            assert len(stored_blobs) == 1

            # Owner can download
            dl = pg_client.get(
                f"/resumes/{resume_id}/download",
                headers={"Authorization": f"Bearer {u1['access_token']}"},
            )
            assert dl.status_code == 200
            assert dl.content == pdf_bytes

            # Other user cannot download
            dl_other = pg_client.get(
                f"/resumes/{resume_id}/download",
                headers={"Authorization": f"Bearer {u2['access_token']}"},
            )
            assert dl_other.status_code == 403

            # Owner can delete -> blob removed
            dele = pg_client.delete(
                f"/resumes/{resume_id}",
                headers={"Authorization": f"Bearer {u1['access_token']}"},
            )
            assert dele.status_code == 204
            assert len(stored_blobs) == 0


def test_concurrent_refresh_requests_only_one_succeeds_and_revokes_on_replay(pg_engine, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy.orm import sessionmaker
    from fastapi import HTTPException
    from app.models.refresh_token import RefreshToken

    monkeypatch.setattr(settings, "JWT_SECRET", "concurrent-refresh-test-secret-32chars")
    SessionFactory = sessionmaker(bind=pg_engine, autocommit=False, autoflush=False)

    db = SessionFactory()
    try:
        user = User(name="Concurrent User", email="concurrent.refresh@example.com", password_hash="x")
        db.add(user)
        db.commit()
        db.refresh(user)
        uid = user.id
        _, refresh_tok, _, _ = auth_service.issue_token_pair(db, user_id=uid)
    finally:
        db.close()

    def _worker():
        s = SessionFactory()
        try:
            auth_service.rotate_refresh_token(s, refresh_tok)
            return "ok"
        except HTTPException as exc:
            return f"err:{exc.status_code}"
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _worker(), range(2)))

    assert results.count("ok") == 1
    assert results.count("err:401") == 1

    # Clean up committed rows in isolated test DB
    db = SessionFactory()
    try:
        db.query(RefreshToken).filter(RefreshToken.user_id == uid).delete()
        db.query(User).filter(User.id == uid).delete()
        db.commit()
    finally:
        db.close()


def test_concurrent_rate_limit_new_key_and_accurate_count(pg_engine, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy.orm import sessionmaker
    from app.models.refresh_token import AuthRateLimit

    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_MAX_ATTEMPTS", 20)
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_WINDOW_SECONDS", 60)
    SessionFactory = sessionmaker(bind=pg_engine, autocommit=False, autoflush=False)
    unique_id = "concurrent-burst-test-key"

    def _hit():
        s = SessionFactory()
        try:
            auth_service.enforce_rate_limit(s, "burst_test", unique_id)
            return "ok"
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: _hit(), range(8)))

    assert results == ["ok"] * 8

    db = SessionFactory()
    try:
        row = db.query(AuthRateLimit).filter(AuthRateLimit.key == f"burst_test:{unique_id}").first()
        assert row is not None
        assert row.attempt_count == 8
        db.delete(row)
        db.commit()
    finally:
        db.close()


def test_production_rejects_null_password_hash_user(pg_client, pg_db, prod_env):
    legacy = User(name="Legacy Null", email="legacy.null@example.com", password_hash=None)
    pg_db.add(legacy)
    pg_db.commit()

    r_no_pw = pg_client.post("/auth/login", json={"email": "legacy.null@example.com"})
    assert r_no_pw.status_code == 401

    r_empty_pw = pg_client.post(
        "/auth/login", json={"email": "legacy.null@example.com", "password": ""}
    )
    assert r_empty_pw.status_code == 401


def test_production_jwt_secret_guard_raises_on_default_or_empty(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "JWT_SECRET", auth_service.DEV_INSECURE_JWT_SECRET)
    with pytest.raises(RuntimeError, match="JWT_SECRET must be set"):
        auth_service.create_access_token(1)

    monkeypatch.setattr(settings, "JWT_SECRET", "")
    with pytest.raises(RuntimeError, match="JWT_SECRET must be set"):
        auth_service.create_access_token(1)


def test_registration_rate_limiting_and_case_insensitive_duplicate(pg_client, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_MAX_ATTEMPTS", 2)
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_WINDOW_SECONDS", 60)

    r1 = pg_client.post(
        "/auth/register",
        json={"name": "Case User", "email": "Case.User@Example.COM", "password": "Password123!"},
    )
    assert r1.status_code == 201

    r_dup = pg_client.post(
        "/auth/register",
        json={"name": "Case User 2", "email": "case.user@example.com", "password": "Password123!"},
    )
    assert r_dup.status_code == 409

    r_limit = pg_client.post(
        "/auth/register",
        json={"name": "Third User", "email": "third.user@example.com", "password": "Password123!"},
    )
    assert r_limit.status_code == 429


def test_refresh_endpoint_rate_limiting(pg_client, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_MAX_ATTEMPTS", 2)
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_WINDOW_SECONDS", 60)

    reg = pg_client.post(
        "/auth/register",
        json={"name": "Refresh Limiter", "email": "refresh.limit@example.com", "password": "Password123!"},
    )
    assert reg.status_code == 201
    csrf = reg.json()["csrf_token"]

    r1 = pg_client.post("/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert r1.status_code == 200
    csrf2 = r1.json()["csrf_token"]

    r2 = pg_client.post("/auth/refresh", headers={"X-CSRF-Token": csrf2})
    assert r2.status_code == 200
    csrf3 = r2.json()["csrf_token"]

    r3 = pg_client.post("/auth/refresh", headers={"X-CSRF-Token": csrf3})
    assert r3.status_code == 429


def test_production_storage_fails_closed_without_azure_config(monkeypatch):
    from app.services.storage_service import StorageConfigurationError, get_resume_storage

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "AZURE_STORAGE_CONNECTION_STRING", None)
    monkeypatch.setattr(settings, "ALLOW_LOCAL_STORAGE_IN_PRODUCTION", False)

    with pytest.raises(StorageConfigurationError):
        get_resume_storage()


def test_local_filesystem_resume_upload_download_delete(pg_client, tmp_path, monkeypatch):
    from app.services.storage_service import LocalResumeStorage

    local_store = LocalResumeStorage(upload_dir=str(tmp_path))
    monkeypatch.setattr("app.services.resume_service.get_resume_storage", lambda: local_store)
    monkeypatch.setattr("app.routers.resumes.get_resume_storage", lambda: local_store)

    reg = pg_client.post(
        "/auth/register",
        json={"name": "Local Store", "email": "local.store@example.com", "password": "Password123!"},
    ).json()

    pdf_bytes = _make_pdf_bytes()
    up = pg_client.post(
        "/resumes/",
        data={"user_id": str(reg["id"])},
        files={"file": ("local.pdf", BytesIO(pdf_bytes), "application/pdf")},
        headers={"Authorization": f"Bearer {reg['access_token']}"},
    )
    assert up.status_code == 201
    rid = up.json()["id"]
    assert len(list(tmp_path.iterdir())) == 1

    dl = pg_client.get(
        f"/resumes/{rid}/download",
        headers={"Authorization": f"Bearer {reg['access_token']}"},
    )
    assert dl.status_code == 200
    assert dl.content == pdf_bytes

    dele = pg_client.delete(
        f"/resumes/{rid}",
        headers={"Authorization": f"Bearer {reg['access_token']}"},
    )
    assert dele.status_code == 204
    assert len(list(tmp_path.iterdir())) == 0


def test_production_csrf_origin_strict_validation(pg_client, prod_env, monkeypatch):
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://app.skilltwin.example.com")

    reg = pg_client.post(
        "/auth/register",
        json={"name": "Origin User", "email": "origin.user@example.com", "password": "Password123!"},
    )
    assert reg.status_code == 201
    csrf = reg.json()["csrf_token"]

    # Missing Origin + Referer -> 403 in production
    assert pg_client.post("/auth/refresh", headers={"X-CSRF-Token": csrf}).status_code == 403

    # Malformed / null Origin -> 403
    assert (
        pg_client.post(
            "/auth/refresh", headers={"X-CSRF-Token": csrf, "Origin": "null"}
        ).status_code
        == 403
    )

    # Untrusted Origin -> 403
    assert (
        pg_client.post(
            "/auth/refresh",
            headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example.com"},
        ).status_code
        == 403
    )

    # Valid configured Origin -> 200
    ok = pg_client.post(
        "/auth/refresh",
        headers={
            "X-CSRF-Token": csrf,
            "Origin": "https://app.skilltwin.example.com",
        },
    )
    assert ok.status_code == 200


def test_migration_downgrade_and_upgrade_roundtrip(pg_test_url):
    import os
    import subprocess
    import sys
    from pathlib import Path

    backend_dir = Path(__file__).resolve().parent.parent
    env = os.environ.copy()
    env["DATABASE_URL"] = pg_test_url
    alembic_exe = Path(sys.executable).parent / ("alembic.exe" if os.name == "nt" else "alembic")
    base_cmd = [str(alembic_exe)] if alembic_exe.exists() else [sys.executable, "-m", "alembic"]

    down = subprocess.run(
        base_cmd + ["downgrade", "b2c3d4e5f6a7"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert down.returncode == 0, down.stderr

    up = subprocess.run(
        base_cmd + ["upgrade", "head"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert up.returncode == 0, up.stderr
