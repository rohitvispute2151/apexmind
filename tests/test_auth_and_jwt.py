"""Backend tests for signup, login, JWT claims/validation, refresh rotation, logout, and rate limits."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import jwt

from app.api.dependencies import get_auth_service, get_current_user
from app.api.routes.router import v1_router
from app.core.config import get_settings
from app.core.rate_limit import AuthRateLimiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_refresh_token,
)
from app.db.session import get_db
from app.services.auth_service import AuthService


class _InMemoryUserStore:
    """In-memory fake implementing UserRepository contract for isolated unit tests."""

    def __init__(self) -> None:
        self.users: dict = {}
        self.refresh_tokens: dict = {}

    async def get_by_id(self, user_id):
        return self.users.get(user_id)

    async def get_by_email_or_username(self, *, email_lower: str, username: str):
        for u in self.users.values():
            if u.email.lower() == email_lower.lower() or u.username.lower() == username.lower():
                return u
        return None

    async def get_by_login_identifier(self, identifier: str):
        norm = identifier.strip().lower()
        for u in self.users.values():
            if u.email.lower() == norm or u.username.lower() == norm:
                return u
        return None

    async def create_user(
        self,
        *,
        email: str,
        username: str,
        name: str,
        password_hash: str,
        is_active: bool = True,
    ):
        now = datetime.now(timezone.utc)
        user = SimpleNamespace(
            id=uuid4(),
            email=email.strip().lower(),
            username=username.strip(),
            name=name.strip(),
            password_hash=password_hash,
            is_active=is_active,
            created_at=now,
            updated_at=now,
            last_login_at=None,
        )
        self.users[user.id] = user
        return user

    async def create_refresh_token(
        self,
        *,
        token_id,
        user_id,
        family_id,
        token_hash: str,
        expires_at: datetime,
    ):
        row = SimpleNamespace(
            id=token_id,
            user_id=user_id,
            family_id=family_id,
            token_hash=token_hash,
            expires_at=expires_at,
            revoked_at=None,
            replaced_by_id=None,
            created_at=datetime.now(timezone.utc),
        )
        self.refresh_tokens[token_hash] = row
        return row

    async def get_refresh_token_by_hash(self, token_hash: str):
        return self.refresh_tokens.get(token_hash)

    async def revoke_refresh_token(self, token, *, replaced_by_id=None) -> None:
        if token.revoked_at is None:
            token.revoked_at = datetime.now(timezone.utc)
        if replaced_by_id is not None:
            token.replaced_by_id = replaced_by_id

    async def revoke_token_family(self, family_id) -> None:
        now = datetime.now(timezone.utc)
        for row in self.refresh_tokens.values():
            if row.family_id == family_id and row.revoked_at is None:
                row.revoked_at = now

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None

    async def refresh(self, instance: object) -> None:
        return None


def _build_test_client(store: _InMemoryUserStore, limiter: AuthRateLimiter) -> TestClient:
    app = FastAPI()
    app.include_router(v1_router)

    async def _fake_db():
        yield store

    def _fake_auth_service() -> AuthService:
        return AuthService(store, user_repo=store, rate_limiter=limiter)

    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[get_auth_service] = _fake_auth_service

    # Patch UserRepository lookup inside get_current_user cleanly via override or monkeypatch
    from app.api import dependencies as deps_mod

    orig_repo = deps_mod.UserRepository
    deps_mod.UserRepository = lambda _session: store  # type: ignore[assignment]
    client = TestClient(app)
    client._orig_user_repo = orig_repo  # type: ignore[attr-defined]
    return client


class TestAuthAndJWT(unittest.TestCase):
    def setUp(self) -> None:
        self.store = _InMemoryUserStore()
        # Dedicated local in-memory limiter (no Redis URL so rate-limit tests stay isolated)
        settings = get_settings().model_copy(
            update={
                "celery_broker_url": "memory://",
                "auth_lockout_threshold": 3,
                "auth_login_rate_limit_per_ip": 20,
                "auth_login_rate_limit_per_account": 10,
                "auth_signup_rate_limit_per_ip": 10,
            }
        )
        self.limiter = AuthRateLimiter(settings=settings)
        self.settings = settings

        self.app = FastAPI()
        self.app.include_router(v1_router)
        self.app.dependency_overrides[get_auth_service] = lambda: AuthService(
            self.store, user_repo=self.store, rate_limiter=self.limiter
        )

        async def _fake_current_db():
            yield self.store

        self.app.dependency_overrides[get_db] = _fake_current_db

        from app.api import dependencies as deps_mod

        self._orig_user_repo = deps_mod.UserRepository
        deps_mod.UserRepository = lambda _session: self.store  # type: ignore[assignment]
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        from app.api import dependencies as deps_mod

        deps_mod.UserRepository = self._orig_user_repo  # type: ignore[assignment]

    def test_signup_valid_duplicate_and_weak_password(self) -> None:
        # Weak / common / short passwords rejected cleanly
        for bad_pw in ("short1", "password123", "abcdefghij", "DriverOne23_driver1"):
            weak = self.client.post(
                "/api/v1/auth/signup",
                json={
                    "email": "Driver1@Example.com",
                    "username": "Driver_One",
                    "name": "Lando Norris",
                    "password": bad_pw,
                },
            )
            self.assertEqual(weak.status_code, 422, msg=f"Password '{bad_pw}' should fail")

        # Valid signup lowercases email, stores Argon2id hash, sets cookies
        ok = self.client.post(
            "/api/v1/auth/signup",
            json={
                "email": "Lando.Norris@Example.COM",
                "username": "Lando_04",
                "name": "Lando Norris",
                "password": "Str0ng!PitWallPassword",
            },
        )
        self.assertEqual(ok.status_code, 201)
        body = ok.json()
        self.assertEqual(body["user"]["email"], "lando.norris@example.com")
        self.assertEqual(body["user"]["username"], "Lando_04")
        self.assertNotIn("password_hash", body["user"])
        self.assertTrue(self.client.cookies.get("apexmind_access"))
        self.assertTrue(self.client.cookies.get("apexmind_refresh"))
        self.assertTrue(self.client.cookies.get("apexmind_csrf"))

        stored_user = next(iter(self.store.users.values()))
        self.assertTrue(stored_user.password_hash.startswith("$argon2id$"))

        # Duplicate email and case-insensitive username return identical generic 409
        dup_email = self.client.post(
            "/api/v1/auth/signup",
            json={
                "email": "lando.norris@example.com",
                "username": "Different_User",
                "name": "Other",
                "password": "Str0ng!AnotherPassword",
            },
        )
        dup_username = self.client.post(
            "/api/v1/auth/signup",
            json={
                "email": "carlos@example.com",
                "username": "lando_04",
                "name": "Other",
                "password": "Str0ng!AnotherPassword",
            },
        )
        self.assertEqual(dup_email.status_code, 409)
        self.assertEqual(dup_username.status_code, 409)
        self.assertEqual(dup_email.json()["detail"], dup_username.json()["detail"])

    def test_login_identifier_modes_identical_errors_and_lockout(self) -> None:
        self.client.post(
            "/api/v1/auth/signup",
            json={
                "email": "Charles@Ferrari.com",
                "username": "Leclerc16",
                "name": "Charles Leclerc",
                "password": "Maranel1o!RacePace99",
            },
        )
        self.client.cookies.clear()

        # Login with username (case-insensitive)
        by_user = self.client.post(
            "/api/v1/auth/login",
            json={"identifier": "leclerc16", "password": "Maranel1o!RacePace99"},
        )
        self.assertEqual(by_user.status_code, 200)
        self.assertIsNotNone(by_user.json()["user"]["last_login_at"])
        self.client.cookies.clear()

        # Login with email
        by_email = self.client.post(
            "/api/v1/auth/login",
            json={"identifier": "CHARLES@FERRARI.COM", "password": "Maranel1o!RacePace99"},
        )
        self.assertEqual(by_email.status_code, 200)
        self.client.cookies.clear()

        # Wrong password vs unknown user return identical status & detail
        unknown = self.client.post(
            "/api/v1/auth/login",
            json={"identifier": "nobody@unknown.com", "password": "WrongPassword123!"},
        )
        wrong_pw = self.client.post(
            "/api/v1/auth/login",
            json={"identifier": "leclerc16", "password": "WrongPassword123!"},
        )
        self.assertEqual(unknown.status_code, 401)
        self.assertEqual(wrong_pw.status_code, 401)
        self.assertEqual(unknown.json()["detail"], wrong_pw.json()["detail"])

        # Repeated failures on leclerc16 trigger lockout (429 + Retry-After)
        self.client.post(
            "/api/v1/auth/login",
            json={"identifier": "leclerc16", "password": "WrongPassword123!"},
        )
        self.client.post(
            "/api/v1/auth/login",
            json={"identifier": "leclerc16", "password": "WrongPassword123!"},
        )
        locked = self.client.post(
            "/api/v1/auth/login",
            json={"identifier": "leclerc16", "password": "Maranel1o!RacePace99"},
        )
        self.assertEqual(locked.status_code, 429)
        self.assertIn("retry-after", {k.lower() for k in locked.headers})

    def test_jwt_claims_expiry_tampering_and_missing_token(self) -> None:
        uid = uuid4()
        token, jti, ttl = create_access_token(uid)
        self.assertEqual(ttl, get_settings().access_token_expire_minutes * 60)
        claims = decode_token(token, expected_type="access")
        self.assertEqual(claims["sub"], str(uid))
        self.assertEqual(claims["jti"], jti)
        self.assertIn("exp", claims)
        self.assertIn("iat", claims)
        self.assertNotIn("email", claims)
        self.assertNotIn("password", claims)

        # Missing token -> 401
        self.assertEqual(self.client.get("/api/v1/auth/me").status_code, 401)

        # Tampered token -> 401
        bad_sig = token[:-4] + "XXXX"
        self.assertEqual(
            self.client.get(
                "/api/v1/auth/me", headers={"Authorization": f"Bearer {bad_sig}"}
            ).status_code,
            401,
        )

        # Expired token -> 401
        cfg = get_settings()
        expired = jwt.encode(
            {
                "sub": str(uid),
                "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
                "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
                "jti": str(uuid4()),
                "type": "access",
            },
            cfg.effective_jwt_secret,
            algorithm=cfg.jwt_algorithm,
        )
        self.assertEqual(
            self.client.get(
                "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}
            ).status_code,
            401,
        )

        # Refresh token cannot be used as access token
        refresh_tok, _, _ = create_refresh_token(uid)
        self.assertEqual(
            self.client.get(
                "/api/v1/auth/me", headers={"Authorization": f"Bearer {refresh_tok}"}
            ).status_code,
            401,
        )

    def test_refresh_rotation_reuse_detection_and_logout_revocation(self) -> None:
        signup_res = self.client.post(
            "/api/v1/auth/signup",
            json={
                "email": "max@redbull.com",
                "username": "Max_01",
                "name": "Max Verstappen",
                "password": "RedBull!FastPace2026",
            },
        )
        self.assertEqual(signup_res.status_code, 201)
        old_refresh = self.client.cookies.get("apexmind_refresh")
        csrf1 = signup_res.json()["csrf_token"]

        # Refresh rotates refresh token & issues new CSRF token
        refreshed = self.client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": csrf1},
        )
        self.assertEqual(refreshed.status_code, 200)
        new_refresh = self.client.cookies.get("apexmind_refresh")
        csrf2 = refreshed.json()["csrf_token"]
        self.assertIsNotNone(new_refresh)
        self.assertNotEqual(old_refresh, new_refresh)

        # Reusing old refresh token fails AND revokes the entire token family
        reuse_client = TestClient(self.app)
        reuse_client.cookies.set("apexmind_refresh", old_refresh)
        reuse_client.cookies.set("apexmind_csrf", csrf1)
        reuse_resp = reuse_client.post(
            "/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf1}
        )
        self.assertEqual(reuse_resp.status_code, 401)

        # Subsequent refresh with the newer token in the compromised family now ALSO fails
        revoked_family_resp = self.client.post(
            "/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf2}
        )
        self.assertEqual(revoked_family_resp.status_code, 401)

        # Re-login and test logout revocation
        login_res = self.client.post(
            "/api/v1/auth/login",
            json={"identifier": "Max_01", "password": "RedBull!FastPace2026"},
        )
        self.assertEqual(login_res.status_code, 200)
        active_refresh = self.client.cookies.get("apexmind_refresh")
        active_csrf = login_res.json()["csrf_token"]

        logout_res = self.client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": active_csrf},
        )
        self.assertEqual(logout_res.status_code, 200)
        self.assertTrue(logout_res.json()["logged_out"])

        # Attempting refresh with logged-out token fails with 401
        replay_logout = TestClient(self.app)
        replay_logout.cookies.set("apexmind_refresh", active_refresh)
        replay_logout.cookies.set("apexmind_csrf", active_csrf)
        self.assertEqual(
            replay_logout.post(
                "/api/v1/auth/refresh", headers={"X-CSRF-Token": active_csrf}
            ).status_code,
            401,
        )


if __name__ == "__main__":
    unittest.main()
