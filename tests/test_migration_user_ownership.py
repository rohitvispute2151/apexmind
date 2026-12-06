"""End-to-end Alembic upgrade & downgrade migration test on a copy of existing data."""

import os
from pathlib import Path
import subprocess
import sys
import unittest
from uuid import uuid4

import psycopg
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.graph.checkpointer import normalize_postgres_conn_string

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestUserOwnershipMigration(unittest.TestCase):
    def test_upgrade_backfill_and_downgrade_on_existing_data(self) -> None:
        raw_url = str(get_settings().database_url)
        pg_url = normalize_postgres_conn_string(raw_url)
        parsed = make_url(pg_url)
        admin_url = parsed.set(database="postgres").render_as_string(hide_password=False)
        temp_db = f"apexmind_mig_test_{uuid4().hex[:8]}"
        temp_async_url = make_url(raw_url).set(database=temp_db).render_as_string(
            hide_password=False
        )
        temp_sync_url = parsed.set(database=temp_db).render_as_string(hide_password=False)

        try:
            with psycopg.connect(admin_url, autocommit=True) as conn:
                conn.execute(f'CREATE DATABASE "{temp_db}"')
        except Exception as exc:
            self.skipTest(f"PostgreSQL unavailable for isolated migration test: {exc}")

        env = dict(os.environ)
        env["APP_DATABASE_URL"] = temp_async_url
        alembic_exe = str(PROJECT_ROOT / ".venv" / "Scripts" / "alembic.exe")
        if not Path(alembic_exe).exists():
            alembic_exe = sys.executable

        def _run_alembic(*args: str) -> None:
            cmd = (
                [alembic_exe, *args]
                if alembic_exe.endswith("alembic.exe")
                else [alembic_exe, "-m", "alembic", *args]
            )
            res = subprocess.run(
                cmd,
                cwd=str(PROJECT_ROOT),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                res.returncode,
                0,
                msg=f"alembic {' '.join(args)} failed:\nSTDOUT:{res.stdout}\nSTDERR:{res.stderr}",
            )

        try:
            # 1. Start at pre-auth schema revision 0dbb8ce9a360
            _run_alembic("upgrade", "0dbb8ce9a360")

            # 2. Insert legacy pre-migration rows into conversations, research_jobs, research_reports
            conv_id = uuid4()
            job_id = uuid4()
            report_id = uuid4()
            with psycopg.connect(temp_sync_url, autocommit=True) as conn:
                conn.execute(
                    "INSERT INTO conversations (id, title, summary) VALUES (%s, %s, %s)",
                    (conv_id, "Legacy Thread", "Legacy summary"),
                )
                conn.execute(
                    """
                    INSERT INTO research_jobs
                        (id, conversation_id, thread_id, query, season, grand_prix, status, progress, retry_count, idempotency_key)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        job_id,
                        conv_id,
                        "legacy-thread-1",
                        "Legacy race strategy query",
                        2024,
                        "Monza",
                        "completed",
                        100,
                        0,
                        "legacy-idem-1",
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO research_reports
                        (id, job_id, title, executive_summary, report_data, markdown_content)
                    VALUES (%s, %s, %s, %s, %s::jsonb, %s)
                    """,
                    (
                        report_id,
                        job_id,
                        "Legacy Report",
                        "Summary",
                        '{"title": "Legacy Report"}',
                        "# Legacy",
                    ),
                )

            # 3. Upgrade to head (a1b2c3d4e5f6) and verify tables, backfill, and NOT NULL
            _run_alembic("upgrade", "head")
            with psycopg.connect(temp_sync_url) as conn:
                legacy_user = conn.execute(
                    "SELECT email, is_active FROM users WHERE email = 'legacy@system.apexmind.local'"
                ).fetchone()
                self.assertIsNotNone(legacy_user)
                self.assertFalse(legacy_user[1])

                job_uid = conn.execute(
                    "SELECT user_id FROM research_jobs WHERE id = %s", (job_id,)
                ).fetchone()
                conv_uid = conn.execute(
                    "SELECT user_id FROM conversations WHERE id = %s", (conv_id,)
                ).fetchone()
                rep_uid = conn.execute(
                    "SELECT user_id FROM research_reports WHERE id = %s", (report_id,)
                ).fetchone()
                self.assertIsNotNone(job_uid[0])
                self.assertEqual(job_uid[0], conv_uid[0])
                self.assertEqual(job_uid[0], rep_uid[0])

                nullables = conn.execute(
                    """
                    SELECT table_name, is_nullable
                    FROM information_schema.columns
                    WHERE table_name IN ('conversations', 'research_jobs', 'research_reports')
                      AND column_name = 'user_id'
                    """
                ).fetchall()
                self.assertEqual(len(nullables), 3)
                for tbl, nullable in nullables:
                    self.assertEqual(nullable, "NO", msg=f"{tbl}.user_id must be NOT NULL")

            # 4. Downgrade back to 0dbb8ce9a360 and verify clean reversion & preserved data
            _run_alembic("downgrade", "0dbb8ce9a360")
            with psycopg.connect(temp_sync_url) as conn:
                users_exists = conn.execute(
                    "SELECT to_regclass('public.users')"
                ).fetchone()[0]
                self.assertIsNone(users_exists)

                preserved = conn.execute(
                    "SELECT query FROM research_jobs WHERE id = %s", (job_id,)
                ).fetchone()
                self.assertEqual(preserved[0], "Legacy race strategy query")
        finally:
            try:
                with psycopg.connect(admin_url, autocommit=True) as conn:
                    conn.execute(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s",
                        (temp_db,),
                    )
                    conn.execute(f'DROP DATABASE IF EXISTS "{temp_db}"')
            except Exception:
                pass


if __name__ == "__main__":
    unittest.main()
