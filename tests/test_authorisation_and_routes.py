"""Authorization isolation tests & automatic unauthenticated 401 sweep across all routes."""

from datetime import datetime, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.db.session import get_db
from app.main import app
from app.repositories.research_repository import ResearchRepository
from app.services.research_runner import ResearchRunner
from app.services.research_service import (
    JobNotFoundError,
    ResearchService,
    ThreadNotFoundError,
)


class _ScopedInMemoryRepo:
    """In-memory ResearchRepository verifying strict user_id ownership filtering."""

    def __init__(self) -> None:
        self.conversations: dict = {}
        self.jobs: dict = {}
        self.reports: dict = {}

    async def get_job_by_id(self, job_id, *, user_id=None):
        job = self.jobs.get(job_id)
        if job is None:
            return None
        if user_id is not None and job.user_id != user_id:
            return None
        return job

    async def get_job_by_idempotency_key(self, idempotency_key: str, *, user_id=None):
        for job in self.jobs.values():
            if job.idempotency_key == idempotency_key and (
                user_id is None or job.user_id == user_id
            ):
                return job
        return None

    async def get_conversation_by_id(self, conversation_id, *, user_id=None):
        conv = self.conversations.get(conversation_id)
        if conv is None:
            return None
        if user_id is not None and conv.user_id != user_id:
            return None
        return conv

    async def get_or_create_conversation_for_thread(
        self, thread_id: str, title: str, *, user_id
    ):
        for job in self.jobs.values():
            if job.thread_id == thread_id and job.user_id == user_id:
                conv = self.conversations.get(job.conversation_id)
                if conv is not None:
                    return conv
        conv = SimpleNamespace(
            id=uuid4(),
            user_id=user_id,
            title=title[:255],
            summary=None,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        self.conversations[conv.id] = conv
        return conv

    async def create_job(
        self,
        *,
        user_id,
        conversation_id,
        thread_id: str,
        query: str,
        season,
        grand_prix,
        idempotency_key,
        status: str = "queued",
    ):
        now = datetime.now(timezone.utc)
        job = SimpleNamespace(
            id=uuid4(),
            user_id=user_id,
            conversation_id=conversation_id,
            thread_id=thread_id,
            query=query,
            season=season,
            grand_prix=grand_prix,
            status=status,
            progress=0,
            error_message=None,
            retry_count=0,
            idempotency_key=idempotency_key,
            started_at=None,
            completed_at=None,
            created_at=now,
            updated_at=now,
        )
        self.jobs[job.id] = job
        return job

    async def get_report_by_job_id(self, job_id, *, user_id=None):
        rep = self.reports.get(job_id)
        if rep is None:
            return None
        if user_id is not None and rep.user_id != user_id:
            return None
        return rep

    async def get_conversation_for_thread(self, thread_id: str, *, user_id=None):
        for job in self.jobs.values():
            if job.thread_id == thread_id and (
                user_id is None or job.user_id == user_id
            ):
                return self.conversations.get(job.conversation_id)
        return None

    async def list_jobs_by_thread_id(
        self, thread_id: str, *, user_id=None, status=None, limit=20, offset=0
    ):
        matched = [
            j
            for j in self.jobs.values()
            if j.thread_id == thread_id
            and (user_id is None or j.user_id == user_id)
            and (status is None or j.status == status)
        ]
        return matched[offset : offset + limit], len(matched)

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None

    async def refresh(self, _instance) -> None:
        return None


class TestRouteAuthAndOwnership(unittest.TestCase):
    def test_every_non_allowlisted_route_returns_401_without_auth(self) -> None:
        """Auto-generated check over app.routes so new routes cannot accidentally ship open."""
        public_allowlist = {
            ("GET", "/health"),
            ("GET", "/api/v1/research/seasons/{year}/races"),
            ("POST", "/api/v1/auth/signup"),
            ("POST", "/api/v1/auth/login"),
            ("POST", "/api/v1/auth/refresh"),
            ("POST", "/api/v1/auth/logout"),
            ("GET", "/openapi.json"),
            ("GET", "/docs"),
            ("GET", "/docs/oauth2-redirect"),
            ("GET", "/redoc"),
        }

        client = TestClient(app, raise_server_exceptions=False)
        checked_routes: list[tuple[str, str]] = []

        def _iter_api_routes(routes, prefix: str = ""):
            for route in routes:
                if isinstance(route, APIRoute):
                    yield (route, f"{prefix}{route.path}")
                elif hasattr(route, "original_router"):
                    ctx_prefix = (
                        getattr(getattr(route, "include_context", None), "prefix", "") or ""
                    )
                    yield from _iter_api_routes(
                        route.original_router.routes, f"{prefix}{ctx_prefix}"
                    )

        for route, full_path in _iter_api_routes(app.routes):
            for method in sorted(route.methods or set()):
                if method in {"HEAD", "OPTIONS"}:
                    continue
                pair = (method, full_path)
                if pair in public_allowlist:
                    continue

                concrete_path = (
                    full_path.replace("{job_id}", str(uuid4()))
                    .replace("{thread_id}", "some-thread-id")
                    .replace("{year}", "2024")
                )
                resp = client.request(method, concrete_path, json={})
                self.assertEqual(
                    resp.status_code,
                    401,
                    msg=f"Unauthenticated {method} {full_path} returned {resp.status_code} instead of 401",
                )
                checked_routes.append(pair)

        # Ensure the sweep actually verified all protected endpoints and no duplicate routes
        self.assertEqual(len(checked_routes), len(set(checked_routes)))
        self.assertGreaterEqual(len(checked_routes), 8)
        self.assertIn(("GET", "/api/v1/auth/me"), checked_routes)
        self.assertIn(("POST", "/api/v1/research"), checked_routes)
        self.assertIn(("GET", "/api/v1/research/{job_id}"), checked_routes)
        self.assertIn(("GET", "/api/v1/research/threads/{thread_id}/history"), checked_routes)

    def test_cookie_unsafe_request_requires_csrf_header(self) -> None:
        user_a = SimpleNamespace(id=uuid4(), is_active=True)
        token_a, _, _ = create_access_token(user_a.id)

        from app.api import dependencies as deps_mod

        orig_repo = deps_mod.UserRepository
        deps_mod.UserRepository = lambda _s: SimpleNamespace(
            get_by_id=AsyncMock(return_value=user_a)
        )  # type: ignore[assignment]

        async def _fake_db():
            yield MagicMock()

        app.dependency_overrides[get_db] = _fake_db
        try:
            client = TestClient(app)
            client.cookies.set("apexmind_access", token_a)
            client.cookies.set("apexmind_csrf", "csrf-secret-xyz")
            missing_csrf = client.post(
                "/api/v1/research",
                json={"query": "Compare pit stops", "season": 2024},
            )
            self.assertEqual(missing_csrf.status_code, 403)
        finally:
            app.dependency_overrides.clear()
            deps_mod.UserRepository = orig_repo  # type: ignore[assignment]


class TestUserOwnershipIsolation(unittest.IsolatedAsyncioTestCase):
    async def test_user_b_cannot_access_user_a_jobs_reports_threads_or_runner(self) -> None:
        repo = _ScopedInMemoryRepo()
        user_a = uuid4()
        user_b = uuid4()

        service = ResearchService(
            MagicMock(),
            repository=repo,  # type: ignore[arg-type]
            enqueue_execute=lambda *a, **k: "task-a",
            enqueue_resume=lambda *a, **k: "task-r",
        )

        created = await service.create_research_job(
            SimpleNamespace(
                query="Analyse 2026 Monaco strategy",
                season=2026,
                grand_prix="Monaco",
                thread_id="shared-thread-name",
                idempotency_key=None,
                require_approval=True,
                run_sync=False,
            ),
            user_id=user_a,
        )
        job_a = repo.jobs[created.job_id]
        job_a.status = "completed"
        repo.reports[job_a.id] = SimpleNamespace(
            id=uuid4(),
            user_id=user_a,
            job_id=job_a.id,
            title="User A Private Report",
            executive_summary="Private summary",
            report_data={"supporting_evidence": []},
            visual_report=None,
            markdown_content="# Private",
            model_name=None,
            token_usage=None,
            created_at=datetime.now(timezone.utc),
        )

        # User A succeeds
        status_a = await service.get_job_status(job_a.id, user_id=user_a)
        self.assertEqual(status_a.job_id, job_a.id)
        report_a = await service.get_job_report(job_a.id, user_id=user_a)
        self.assertEqual(report_a.title, "User A Private Report")
        hist_a = await service.get_thread_history("shared-thread-name", user_id=user_a)
        self.assertEqual(hist_a.total, 1)

        # User B gets 404-mapped domain errors across direct UUID & thread lookups
        with self.assertRaises(JobNotFoundError):
            await service.get_job_status(job_a.id, user_id=user_b)
        with self.assertRaises(JobNotFoundError):
            await service.get_job_report(job_a.id, user_id=user_b)
        with self.assertRaises(JobNotFoundError):
            await service.resume_job(job_a.id, SimpleNamespace(approved=True, comment=None, run_sync=False), user_id=user_b)
        with self.assertRaises(ThreadNotFoundError):
            await service.get_thread_history("shared-thread-name", user_id=user_b)

        # User B creating a thread with the exact same thread_id string creates their OWN isolated conversation
        created_b = await service.create_research_job(
            SimpleNamespace(
                query="User B own Monaco question",
                season=2026,
                grand_prix="Monaco",
                thread_id="shared-thread-name",
                idempotency_key=None,
                require_approval=False,
                run_sync=False,
            ),
            user_id=user_b,
        )
        self.assertNotEqual(
            repo.jobs[created_b.job_id].conversation_id, job_a.conversation_id
        )
        hist_b = await service.get_thread_history("shared-thread-name", user_id=user_b)
        self.assertEqual(hist_b.total, 1)
        self.assertEqual(hist_b.jobs[0].job_id, created_b.job_id)

        # Worker runner also refuses execution when passed wrong user_id
        fake_session = MagicMock()
        fake_session.scalar = AsyncMock(return_value=None)
        runner = ResearchRunner()
        with self.assertRaises(ValueError):
            await runner.execute_job(fake_session, job_a.id, user_id=user_b)

    async def test_route_404_when_user_b_requests_user_a_uuid_over_http(self) -> None:
        repo = _ScopedInMemoryRepo()
        user_a = SimpleNamespace(id=uuid4(), email="a@f1.com", username="user_a", name="A", is_active=True)
        user_b = SimpleNamespace(id=uuid4(), email="b@f1.com", username="user_b", name="B", is_active=True)

        svc = ResearchService(
            MagicMock(),
            repository=repo,  # type: ignore[arg-type]
            enqueue_execute=lambda *a, **k: "t-a",
        )
        created = await svc.create_research_job(
            SimpleNamespace(
                query="Secret strategy",
                season=2024,
                grand_prix="Monza",
                thread_id="thread-secret-a",
                idempotency_key=None,
                require_approval=False,
                run_sync=False,
            ),
            user_id=user_a.id,
        )

        token_b, _, _ = create_access_token(user_b.id)
        from app.api import dependencies as deps_mod

        orig_repo = deps_mod.UserRepository
        deps_mod.UserRepository = lambda _s: SimpleNamespace(
            get_by_id=AsyncMock(return_value=user_b)
        )  # type: ignore[assignment]

        from app.api.dependencies import get_research_service

        async def _fake_db():
            yield MagicMock()

        app.dependency_overrides[get_db] = _fake_db
        app.dependency_overrides[get_research_service] = lambda: svc
        try:
            client = TestClient(app)
            hdr = {"Authorization": f"Bearer {token_b}"}
            self.assertEqual(
                client.get(f"/api/v1/research/{created.job_id}", headers=hdr).status_code,
                404,
            )
            self.assertEqual(
                client.get(f"/api/v1/research/{created.job_id}/report", headers=hdr).status_code,
                404,
            )
            self.assertEqual(
                client.get(f"/api/v1/research/{created.job_id}/report/markdown", headers=hdr).status_code,
                404,
            )
            self.assertEqual(
                client.post(f"/api/v1/research/{created.job_id}/resume", json={}, headers=hdr).status_code,
                404,
            )
            self.assertEqual(
                client.get("/api/v1/research/threads/thread-secret-a/history", headers=hdr).status_code,
                404,
            )
        finally:
            app.dependency_overrides.clear()
            deps_mod.UserRepository = orig_repo  # type: ignore[assignment]


if __name__ == "__main__":
    unittest.main()
