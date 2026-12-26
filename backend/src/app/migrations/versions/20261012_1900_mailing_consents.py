"""Информационные рассылки: журнал согласий, состояние отзыва, очередь дайджеста.

`users.marketing_withdrawn_at` — третье состояние согласия: прежде
«отозвано» и «не давали» хранились одинаково, пустой отметкой.

`mailing_consent_events` — журнал: когда, откуда и с какого адреса согласие
было дано и отозвано. Документ согласия обещает хранить время подписки и
отписки, а перезаписываемая отметка помнит только последнее.

`digest_deliveries` — исходящая очередь и журнал итогов: один выпуск на
читателя в неделю, уникальность на уровне схемы.

Данные приводятся к правилу «письма — только по согласию»:

- согласие есть, тумблер выключен — читатель отписался ссылкой или в
  кабинете, а отметка согласия осталась: согласие считается отозванным в
  момент последней правки настроек;
- тумблер включён, согласия нет — тумблер гасится. Так включался дайджест
  у аккаунтов, заведённых мимо формы регистрации: значение по умолчанию было
  `true`, и письма шли людям, не дававшим согласия;
- действующие согласия получают первую строку журнала со своей датой и
  адресом.

Откат убирает журнал, очередь и отметку отзыва; погашенные тумблеры не
включаются обратно — включить их значило бы снова писать без согласия.

Revision ID: 0043_mailing_consents
Revises: 0042_push_without_moderation
Create Date: 2026-10-12 19:00

"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0043_mailing_consents"
down_revision: str | Sequence[str] | None = "0042_push_without_moderation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"
_SOURCE = sa.Enum(
    "signup",
    "settings",
    "unsubscribe_link",
    "migration",
    name="consentsource",
    native_enum=False,
    length=32,
)
_STATUS = sa.Enum(
    "pending",
    "sending",
    "sent",
    "failed",
    "skipped",
    name="digeststatus",
    native_enum=False,
    length=32,
)


def _stamps() -> list[sa.Column[Any]]:
    """Первичный ключ и метки времени — как у всех таблиц проекта."""
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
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
    ]


def upgrade() -> None:
    """Заводит журнал согласий и очередь, приводит данные к согласию."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.add_column(
        "users",
        sa.Column("marketing_withdrawn_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.alter_column("user_settings", "email_digest", server_default=sa.text("false"))
    _create_events()
    _create_deliveries()
    _reconcile()
    op.create_check_constraint(
        op.f("ck_users_marketing_consent_state"),
        "users",
        "marketing_consent_at IS NULL OR marketing_withdrawn_at IS NULL",
    )


def _create_events() -> None:
    """Журнал согласий."""
    op.create_table(
        "mailing_consent_events",
        *_stamps(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("source", _SOURCE, nullable=False),
        sa.Column("ip", sa.String(length=45), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_mailing_consent_events_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mailing_consent_events")),
    )
    op.create_index(
        op.f("ix_mailing_consent_events_created_at"),
        "mailing_consent_events",
        ["created_at"],
    )
    op.create_index(
        op.f("ix_mailing_consent_events_user_id"),
        "mailing_consent_events",
        ["user_id"],
    )


def _create_deliveries() -> None:
    """Очередь и журнал выпусков дайджеста."""
    op.create_table(
        "digest_deliveries",
        *_stamps(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("issue", sa.String(length=8), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", _STATUS, nullable=False),
        sa.Column("attempts", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("entries", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("last_error", sa.String(length=120), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_digest_deliveries_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_digest_deliveries")),
    )
    op.create_index(op.f("ix_digest_deliveries_created_at"), "digest_deliveries", ["created_at"])
    op.create_index(
        "uq_digest_deliveries_once",
        "digest_deliveries",
        ["user_id", "issue"],
        unique=True,
    )
    op.create_index(
        "ix_digest_deliveries_due",
        "digest_deliveries",
        ["next_attempt_at"],
        postgresql_where=sa.text("status IN ('pending', 'sending')"),
    )


def _reconcile() -> None:
    """Приводит прежние данные к правилу «письма — только по согласию»."""
    # Первая строка журнала у каждого, кто когда-либо давал согласие, — с его
    # датой и адресом.
    op.execute(
        sa.text(
            "INSERT INTO mailing_consent_events "
            "(id, created_at, updated_at, user_id, granted, source, ip) "
            "SELECT gen_random_uuid(), u.marketing_consent_at, u.marketing_consent_at, "
            "u.id, true, 'migration', u.consent_ip "
            "FROM users u WHERE u.marketing_consent_at IS NOT NULL",
        ),
    )
    # Согласие есть, тумблер выключен: отписка, которую не дописали в согласие.
    op.execute(
        sa.text(
            "INSERT INTO mailing_consent_events "
            "(id, created_at, updated_at, user_id, granted, source, ip) "
            "SELECT gen_random_uuid(), s.updated_at, s.updated_at, u.id, false, "
            "'migration', NULL "
            "FROM users u JOIN user_settings s ON s.user_id = u.id "
            "WHERE u.marketing_consent_at IS NOT NULL AND NOT s.email_digest",
        ),
    )
    op.execute(
        sa.text(
            "UPDATE users u SET marketing_withdrawn_at = s.updated_at, "
            "marketing_consent_at = NULL "
            "FROM user_settings s "
            "WHERE s.user_id = u.id AND u.marketing_consent_at IS NOT NULL "
            "AND NOT s.email_digest",
        ),
    )
    # Тумблер включён без согласия: писать таким читателям нельзя.
    op.execute(
        sa.text(
            "UPDATE user_settings s SET email_digest = false "
            "FROM users u WHERE u.id = s.user_id AND s.email_digest "
            "AND u.marketing_consent_at IS NULL",
        ),
    )


def downgrade() -> None:
    """Убирает журнал, очередь и отметку отзыва."""
    op.drop_constraint(op.f("ck_users_marketing_consent_state"), "users", type_="check")
    op.drop_index("ix_digest_deliveries_due", table_name="digest_deliveries")
    op.drop_index("uq_digest_deliveries_once", table_name="digest_deliveries")
    op.drop_index(op.f("ix_digest_deliveries_created_at"), table_name="digest_deliveries")
    op.drop_table("digest_deliveries")
    op.drop_index(op.f("ix_mailing_consent_events_user_id"), table_name="mailing_consent_events")
    op.drop_index(
        op.f("ix_mailing_consent_events_created_at"),
        table_name="mailing_consent_events",
    )
    op.drop_table("mailing_consent_events")
    op.alter_column("user_settings", "email_digest", server_default=None)
    op.drop_column("users", "marketing_withdrawn_at")
