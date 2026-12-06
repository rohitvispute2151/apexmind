"""add users auth and ownership

Revision ID: a1b2c3d4e5f6
Revises: 0dbb8ce9a360
Create Date: 2026-12-06 13:15:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "0dbb8ce9a360"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LEGACY_SYSTEM_USER_ID = "00000000-0000-0000-0000-000000000001"


def upgrade() -> None:
    """Add users, refresh_tokens, and backfill/enforce user_id ownership."""
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "char_length(username) >= 3",
            name="ck_users_username_min_len",
        ),
        sa.CheckConstraint(
            "email = lower(email)",
            name="ck_users_email_lowercase",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("username"),
    )
    op.create_index(
        "uq_users_email_lower",
        "users",
        [sa.text("lower(email)")],
        unique=True,
    )
    op.create_index(
        "uq_users_username_lower",
        "users",
        [sa.text("lower(username)")],
        unique=True,
    )

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("family_id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        op.f("ix_refresh_tokens_expires_at"),
        "refresh_tokens",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_refresh_tokens_family_id"),
        "refresh_tokens",
        ["family_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_refresh_tokens_user_id"),
        "refresh_tokens",
        ["user_id"],
        unique=False,
    )

    # Step 1: Add nullable user_id columns first so existing rows can be backfilled safely.
    op.add_column("conversations", sa.Column("user_id", sa.UUID(), nullable=True))
    op.add_column("research_jobs", sa.Column("user_id", sa.UUID(), nullable=True))
    op.add_column("research_reports", sa.Column("user_id", sa.UUID(), nullable=True))

    conn = op.get_bind()
    existing_count = conn.execute(
        sa.text(
            "SELECT (SELECT COUNT(*) FROM conversations) + "
            "(SELECT COUNT(*) FROM research_jobs) + "
            "(SELECT COUNT(*) FROM research_reports)"
        )
    ).scalar_one()

    if existing_count and int(existing_count) > 0:
        conn.execute(
            sa.text(
                """
                INSERT INTO users (id, email, username, name, password_hash, is_active)
                VALUES (:uid, 'legacy@system.apexmind.local', 'legacy_system', 'Legacy System User', '!unusable-legacy-account!', false)
                ON CONFLICT (id) DO NOTHING
                """
            ),
            {"uid": LEGACY_SYSTEM_USER_ID},
        )
        conn.execute(
            sa.text(
                "UPDATE conversations SET user_id = :uid WHERE user_id IS NULL"
            ),
            {"uid": LEGACY_SYSTEM_USER_ID},
        )
        conn.execute(
            sa.text(
                """
                UPDATE research_jobs rj
                SET user_id = COALESCE(
                    (SELECT c.user_id FROM conversations c WHERE c.id = rj.conversation_id),
                    :uid
                )
                WHERE rj.user_id IS NULL
                """
            ),
            {"uid": LEGACY_SYSTEM_USER_ID},
        )
        conn.execute(
            sa.text(
                """
                UPDATE research_reports rr
                SET user_id = COALESCE(
                    (SELECT rj.user_id FROM research_jobs rj WHERE rj.id = rr.job_id),
                    :uid
                )
                WHERE rr.user_id IS NULL
                """
            ),
            {"uid": LEGACY_SYSTEM_USER_ID},
        )

    # Step 2: Enforce NOT NULL, foreign keys, and indexes.
    op.alter_column("conversations", "user_id", existing_type=sa.UUID(), nullable=False)
    op.create_index(
        op.f("ix_conversations_user_id"),
        "conversations",
        ["user_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_conversations_user_id_users",
        "conversations",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.alter_column("research_jobs", "user_id", existing_type=sa.UUID(), nullable=False)
    op.create_index(
        op.f("ix_research_jobs_user_id"),
        "research_jobs",
        ["user_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_research_jobs_user_id_users",
        "research_jobs",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint(
        "uq_research_jobs_idempotency_key",
        "research_jobs",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_research_jobs_user_idempotency_key",
        "research_jobs",
        ["user_id", "idempotency_key"],
    )

    op.alter_column("research_reports", "user_id", existing_type=sa.UUID(), nullable=False)
    op.create_index(
        op.f("ix_research_reports_user_id"),
        "research_reports",
        ["user_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_research_reports_user_id_users",
        "research_reports",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    """Revert user ownership columns, refresh_tokens, and users tables."""
    op.drop_constraint(
        "fk_research_reports_user_id_users",
        "research_reports",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_research_reports_user_id"), table_name="research_reports")
    op.drop_column("research_reports", "user_id")

    op.drop_constraint(
        "uq_research_jobs_user_idempotency_key",
        "research_jobs",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_research_jobs_idempotency_key",
        "research_jobs",
        ["idempotency_key"],
    )
    op.drop_constraint(
        "fk_research_jobs_user_id_users",
        "research_jobs",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_research_jobs_user_id"), table_name="research_jobs")
    op.drop_column("research_jobs", "user_id")

    op.drop_constraint(
        "fk_conversations_user_id_users",
        "conversations",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_conversations_user_id"), table_name="conversations")
    op.drop_column("conversations", "user_id")

    op.drop_index(op.f("ix_refresh_tokens_user_id"), table_name="refresh_tokens")
    op.drop_index(op.f("ix_refresh_tokens_family_id"), table_name="refresh_tokens")
    op.drop_index(op.f("ix_refresh_tokens_expires_at"), table_name="refresh_tokens")
    op.drop_table("refresh_tokens")

    op.drop_index("uq_users_username_lower", table_name="users")
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_table("users")
