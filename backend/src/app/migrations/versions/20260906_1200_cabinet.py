"""cabinet

Кабинет: настройки, смена почты и уведомления, пригодные к работе.

Ревизия делает четыре вещи.

Первое — убирает `follow_system_theme`. Тема имеет три состояния, а флаг
рядом с `users.theme` описывал третье вторым способом; два источника правды
расходились молча.

Второе — доводит `user_settings` до того, что обещает кабинет: у дайджеста
появляются день, час и часовой пояс читателя (рассылка по серверному времени
приходила бы половине подписчиков ночью) и отметка последней отправки, без
которой повторный запуск задачи шлёт второе письмо; уведомления об ответах
разделяются на сайт и почту — это разные каналы с разной ценой ошибки.

Третье — заводит `email_change_requests`. Почта это ключ от аккаунта: вход по
коду идёт на неё же, и смена адреса одним PATCH'ем превращала бы угнанную
вкладку в захват аккаунта.

Четвёртое — учит `notifications` быть лентой: снимок события в `payload`,
ключ разового события с уникальным индексом (повторный голос, повторная
доставка и гонка дают одну строку, а не три) и индексы под курсорную выборку
и счётчик непрочитанного.

Revision ID: 0021_cabinet
Revises: 0020_leo_agent_actions
Create Date: 2026-09-06 12:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021_cabinet"
down_revision: str | Sequence[str] | None = "0020_leo_agent_actions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _settings() -> None:
    """Дайджест по местному времени, письма об ответах и приватность."""
    op.add_column(
        "user_settings",
        sa.Column("digest_weekday", sa.SmallInteger(), server_default="1", nullable=False),
    )
    op.add_column(
        "user_settings",
        sa.Column("digest_hour", sa.SmallInteger(), server_default="9", nullable=False),
    )
    op.add_column(
        "user_settings",
        sa.Column(
            "timezone",
            sa.String(length=64),
            server_default="Europe/Moscow",
            nullable=False,
        ),
    )
    op.add_column(
        "user_settings",
        sa.Column("digest_sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "user_settings",
        sa.Column("reply_emails", sa.Boolean(), server_default="true", nullable=False),
    )
    op.add_column(
        "user_settings",
        sa.Column("profile_public", sa.Boolean(), server_default="true", nullable=False),
    )
    op.create_check_constraint(
        "digest_weekday_range",
        "user_settings",
        "digest_weekday BETWEEN 0 AND 6",
    )
    op.create_check_constraint(
        "digest_hour_range",
        "user_settings",
        "digest_hour BETWEEN 0 AND 23",
    )
    # Флаг переезжает в `users.theme` до того, как исчезнет: у кого он был
    # выключен, тот выбирал тему руками, и «как в системе» ему навязывать
    # нельзя. Значение при этом ставится только там, где тема ещё системная.
    op.execute(
        """
        UPDATE users
           SET theme = 'light'
          FROM user_settings
         WHERE user_settings.user_id = users.id
           AND user_settings.follow_system_theme = false
           AND users.theme = 'system'
        """,
    )
    op.drop_column("user_settings", "follow_system_theme")

    # Кого рассылка обходит каждый час. Предикат отбирает подписчиков, а
    # индекс не даёт холостому запуску читать таблицу пользователей целиком.
    op.create_index(
        "ix_user_settings_digest_due",
        "user_settings",
        ["digest_sent_at"],
        postgresql_where=sa.text("email_digest"),
    )


def _email_change_requests() -> None:
    """Заявки на смену адреса аккаунта."""
    op.create_table(
        "email_change_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("new_email", sa.String(length=320), nullable=False),
        sa.Column("code_hash", sa.String(length=255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("sends", sa.Integer(), server_default="1", nullable=False),
        sa.Column("requested_ip", sa.String(length=45), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_email_change_requests_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_email_change_requests")),
    )
    op.create_index(
        op.f("ix_email_change_requests_created_at"),
        "email_change_requests",
        ["created_at"],
    )
    op.create_index(
        "ix_email_change_open",
        "email_change_requests",
        ["user_id", sa.text("created_at DESC")],
        postgresql_where=sa.text("used_at IS NULL AND cancelled_at IS NULL"),
    )


def _notifications() -> None:
    """Снимок события, ключ разового события и индексы ленты."""
    op.add_column(
        "notifications",
        sa.Column("dedupe_key", sa.String(length=120), nullable=True),
    )
    op.create_index(
        "ix_notifications_user_feed",
        "notifications",
        ["user_id", sa.text("created_at DESC"), sa.text("id DESC")],
    )
    op.create_index(
        "ix_notifications_unread_only",
        "notifications",
        ["user_id"],
        postgresql_where=sa.text("read_at IS NULL"),
    )
    op.create_index(
        "uq_notifications_dedupe",
        "notifications",
        ["user_id", "dedupe_key"],
        unique=True,
        postgresql_where=sa.text("dedupe_key IS NOT NULL"),
    )


def upgrade() -> None:
    """Настройки, заявки на смену почты и лента уведомлений."""
    _settings()
    _email_change_requests()
    _notifications()


def downgrade() -> None:
    """Возврат к прежней схеме."""
    op.drop_index("uq_notifications_dedupe", table_name="notifications")
    op.drop_index("ix_notifications_unread_only", table_name="notifications")
    op.drop_index("ix_notifications_user_feed", table_name="notifications")
    op.drop_column("notifications", "dedupe_key")

    op.drop_index("ix_email_change_open", table_name="email_change_requests")
    op.drop_index(
        op.f("ix_email_change_requests_created_at"),
        table_name="email_change_requests",
    )
    op.drop_table("email_change_requests")

    op.drop_index("ix_user_settings_digest_due", table_name="user_settings")
    op.add_column(
        "user_settings",
        sa.Column("follow_system_theme", sa.Boolean(), server_default="true", nullable=False),
    )
    op.drop_constraint("digest_hour_range", "user_settings", type_="check")
    op.drop_constraint("digest_weekday_range", "user_settings", type_="check")
    op.drop_column("user_settings", "profile_public")
    op.drop_column("user_settings", "reply_emails")
    op.drop_column("user_settings", "digest_sent_at")
    op.drop_column("user_settings", "timezone")
    op.drop_column("user_settings", "digest_hour")
    op.drop_column("user_settings", "digest_weekday")
