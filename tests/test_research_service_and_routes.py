import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user, get_research_service
from app.api.routes.router import v1_router
from app.api.schemas.research import (
    ResearchRequest,
    ResearchResumeRequest,
)
from app.services.openf1 import OpenF1Service
from app.services.research_service import (
    ExternalDataError,
    JobNotFoundError,
    JobNotResumableError,
    ReportNotReadyError,
    ResearchService,
    ThreadNotFoundError,
)
from app.worker.celery_app import celery_app
from app.worker.tasks import (
    enqueue_execute_research_job,
    enqueue_resume_research_job,
)


def _fake_job(
    *,
    status: str = "queued",
    thread_id: str = "conversation-123",
    retry_count: int = 0,
    user_id=None,
):
    now = datetime.now(timezone.utc)
    return SimpleNamespace(
        id=uuid4(),
        user_id=user_id or uuid4(),
        conversation_id=uuid4(),
        thread_id=thread_id,
        query="Compare McLaren and Ferrari pit strategies",
        season=2024,
        grand_prix="Abu Dhabi",
        status=status,
        progress=0,
        error_message=None,
        retry_count=retry_count,
        started_at=None,
        completed_at=None,
        created_at=now,
        updated_at=now,
    )


class TestResearchServiceAndCelery(unittest.IsolatedAsyncioTestCase):
    async def test_create_job_enqueues_celery_task(self) -> None:
        job = _fake_job(status="queued")
        conv = SimpleNamespace(id=job.conversation_id, summary="prior summary")

        repo = MagicMock()
        repo.get_job_by_idempotency_key = AsyncMock(return_value=None)
        repo.get_or_create_conversation_for_thread = AsyncMock(return_value=conv)
        repo.create_job = AsyncMock(return_value=job)
        repo.commit = AsyncMock()
        repo.refresh = AsyncMock()

        enqueued_calls: list[tuple] = []

        def fake_enqueue(job_id, *, user_id=None, require_approval=False):
            enqueued_calls.append((job_id, user_id, require_approval))
            return "celery-task-123"

        service = ResearchService(
            MagicMock(),
            repository=repo,
            enqueue_execute=fake_enqueue,
        )
        res = await service.create_research_job(
            ResearchRequest(
                query="Compare McLaren and Ferrari pit strategies",
                season=2024,
                grand_prix="Abu Dhabi",
                thread_id="conversation-123",
                require_approval=True,
            ),
            user_id=job.user_id,
        )
        self.assertEqual(res.job_id, job.id)
        self.assertEqual(res.status, "queued")
        self.assertEqual(res.task_id, "celery-task-123")
        self.assertEqual(enqueued_calls, [(job.id, job.user_id, True)])

    async def test_resume_waiting_job_enqueues_celery_resume(self) -> None:
        job = _fake_job(status="waiting_for_approval", retry_count=0)
        repo = MagicMock()
        repo.get_job_by_id = AsyncMock(return_value=job)
        repo.commit = AsyncMock()
        repo.refresh = AsyncMock()

        resume_calls: list[tuple] = []

        def fake_enqueue_resume(job_id, *, user_id=None, approved=True, comment=None):
            resume_calls.append((job_id, user_id, approved, comment))
            return "celery-resume-456"

        service = ResearchService(
            MagicMock(),
            repository=repo,
            enqueue_resume=fake_enqueue_resume,
        )
        res = await service.resume_job(
            job.id,
            ResearchResumeRequest(approved=True, comment="Go ahead"),
            user_id=job.user_id,
        )
        self.assertEqual(res.status, "queued")
        self.assertEqual(res.retry_count, 1)
        self.assertEqual(res.task_id, "celery-resume-456")
        self.assertEqual(resume_calls, [(job.id, job.user_id, True, "Go ahead")])

    async def test_service_domain_errors(self) -> None:
        running_job = _fake_job(status="running")
        repo = MagicMock()
        repo.get_job_by_id = AsyncMock(side_effect=[None, running_job, running_job])
        repo.get_conversation_for_thread = AsyncMock(return_value=None)
        repo.list_jobs_by_thread_id = AsyncMock(return_value=([], 0))

        service = ResearchService(MagicMock(), repository=repo)

        with self.assertRaises(JobNotFoundError):
            await service.get_job_status(uuid4())
        with self.assertRaises(ReportNotReadyError):
            await service.get_job_report(running_job.id)
        with self.assertRaises(JobNotResumableError):
            await service.resume_job(running_job.id, ResearchResumeRequest())
        with self.assertRaises(ThreadNotFoundError):
            await service.get_thread_history("missing-thread")

    async def test_get_season_races_filters_cancelled_and_dedupes(self) -> None:
        import httpx

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json=[
                    {
                        "session_key": 9140,
                        "meeting_key": 1216,
                        "country_name": "Belgium",
                        "location": "Spa-Francorchamps",
                        "circuit_short_name": "Spa-Francorchamps",
                        "is_cancelled": False,
                        "date_start": "2023-07-30T13:00:00+00:00",
                    },
                    {
                        "session_key": 9999,
                        "meeting_key": 1200,
                        "country_name": "Italy",
                        "location": "Imola",
                        "circuit_short_name": "Imola",
                        "is_cancelled": True,
                        "date_start": "2023-05-21T13:00:00+00:00",
                    },
                ],
            )

        openf1 = OpenF1Service(client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
        service = ResearchService(MagicMock(), repository=MagicMock())
        try:
            res = await service.get_season_races(2023, openf1_service=openf1)
            self.assertEqual(res.year, 2023)
            self.assertEqual(len(res.races), 1)
            self.assertEqual(res.races[0].value, "Belgium")
            self.assertEqual(res.races[0].label, "Belgium — Spa-Francorchamps")
        finally:
            await openf1._client.aclose()

    def test_celery_app_redis_config_and_enqueue_helpers(self) -> None:
        self.assertTrue(str(celery_app.conf.broker_url).startswith("redis://"))
        self.assertTrue(str(celery_app.conf.result_backend).startswith("redis://"))

        job_id = uuid4()
        user_id = uuid4()
        with patch("app.worker.tasks.execute_research_job_task.delay") as mock_exec:
            mock_exec.return_value = SimpleNamespace(id="t-exec")
            tid = enqueue_execute_research_job(job_id, user_id=user_id, require_approval=True)
            self.assertEqual(tid, "t-exec")
            mock_exec.assert_called_once_with(str(job_id), True, str(user_id))

        with patch("app.worker.tasks.resume_research_job_task.delay") as mock_res:
            mock_res.return_value = SimpleNamespace(id="t-res")
            tid = enqueue_resume_research_job(job_id, user_id=user_id, approved=False, comment="No")
            self.assertEqual(tid, "t-res")
            mock_res.assert_called_once_with(str(job_id), False, "No", str(user_id))


class TestDecoupledAPIRoutes(unittest.TestCase):
    def setUp(self) -> None:
        self.test_app = FastAPI()
        self.test_app.include_router(v1_router)
        self.mock_service = MagicMock(spec=ResearchService)
        self.fake_user = SimpleNamespace(
            id=uuid4(),
            email="engineer@example.com",
            username="engineer",
            name="Engineer",
            is_active=True,
        )
        self.test_app.dependency_overrides[get_research_service] = (
            lambda: self.mock_service
        )
        self.test_app.dependency_overrides[get_current_user] = (
            lambda: self.fake_user
        )
        self.client = TestClient(self.test_app)

    def test_create_and_validation_routes(self) -> None:
        job_id = uuid4()
        self.mock_service.create_research_job = AsyncMock(
            return_value={
                "job_id": job_id,
                "thread_id": "conversation-123",
                "status": "queued",
                "task_id": "celery-1",
                "interrupt": None,
            }
        )
        resp = self.client.post(
            "/api/v1/research",
            json={
                "query": "Compare McLaren and Ferrari's pit strategies at the 2024 Abu Dhabi GP",
                "season": 2024,
                "grand_prix": "Abu Dhabi",
                "thread_id": "conversation-123",
            },
        )
        self.assertEqual(resp.status_code, 202)
        self.assertEqual(resp.json()["status"], "queued")
        self.assertEqual(resp.json()["task_id"], "celery-1")

        bad = self.client.post("/api/v1/research", json={"query": "x"})
        self.assertEqual(bad.status_code, 422)

    def test_route_error_mapping(self) -> None:
        job_id = uuid4()
        self.mock_service.get_job_status = AsyncMock(
            side_effect=JobNotFoundError("not found")
        )
        self.assertEqual(
            self.client.get(f"/api/v1/research/{job_id}").status_code, 404
        )

        self.mock_service.get_job_report = AsyncMock(
            side_effect=ReportNotReadyError("not ready")
        )
        self.assertEqual(
            self.client.get(f"/api/v1/research/{job_id}/report").status_code, 409
        )

        self.mock_service.resume_job = AsyncMock(
            side_effect=JobNotResumableError("cannot resume")
        )
        self.assertEqual(
            self.client.post(f"/api/v1/research/{job_id}/resume", json={}).status_code,
            409,
        )

        self.mock_service.get_thread_history = AsyncMock(
            side_effect=ThreadNotFoundError("no history")
        )
        self.assertEqual(
            self.client.get("/api/v1/research/threads/missing/history").status_code,
            404,
        )

        self.mock_service.get_season_races = AsyncMock(
            return_value={"year": 2024, "races": []}
        )
        self.assertEqual(
            self.client.get("/api/v1/research/seasons/2024/races").status_code, 200
        )
        self.assertEqual(
            self.client.get("/api/v1/research/seasons/1990/races").status_code, 422
        )
        self.mock_service.get_season_races = AsyncMock(
            side_effect=ExternalDataError("upstream failed")
        )
        self.assertEqual(
            self.client.get("/api/v1/research/seasons/2024/races").status_code, 502
        )


if __name__ == "__main__":
    unittest.main()
