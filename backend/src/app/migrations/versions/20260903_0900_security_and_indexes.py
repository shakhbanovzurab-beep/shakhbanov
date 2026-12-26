"""security hardening and index coverage

Ревизия закрывает находки аудита, которым нужна схема.

Безопасность:
  * `users.token_version` — отзыв ранее выданных access-токенов;
  * `magic_links` — одноразовость ссылки входа;
  * `newsletter_subscribers.confirm_token` — отдельный токен подтверждения,
    прежде подтверждение и отписка ходили по одному значению;
  * `posts.edited_by_id` — след того, кто правил материал;
  * `comment_attachments.comment_id` становится необязательным: загруженное
    вложение существует до того, как появится комментарий, а прежнее NOT NULL
    делало всю ветку вложений недостижимой.

Производительность: уникальный индекс по `lower(email)` вместо индекса по
столбцу (все обращения нормализуют адрес, и прежний индекс не использовался
ни разу), покрытие восемнадцати внешних ключей и частичные индексы под
предикаты, которыми выбираются рабочие наборы.

Все индексы строятся CONCURRENTLY вне транзакции: на живой таблице обычный
CREATE INDEX держит SHARE-блокировку и останавливает запись на всё время
построения. `lock_timeout` не даёт ревизии встать в очередь навсегда, если
блокировку кто-то уже держит.

Revision ID: 0015_security_and_indexes
Revises: 0014_seo_description_repair
Create Date: 2026-09-03 09:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_security_and_indexes"
down_revision: str | None = "0014_seo_description_repair"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Внешние ключи без собственного индекса. Каскадное удаление по каждому из них
# просматривало дочернюю таблицу целиком, а страницы тега и автора — таблицы
# связей и материалов.
_FK_INDEXES: tuple[tuple[str, str, str], ...] = (
    ("ix_comment_attachments_comment_id", "comment_attachments", "comment_id"),
    ("ix_comment_attachments_uploaded_by_id", "comment_attachments", "uploaded_by_id"),
    ("ix_comment_votes_user_id", "comment_votes", "user_id"),
    ("ix_comments_author_id", "comments", "author_id"),
    ("ix_comments_moderated_by_id", "comments", "moderated_by_id"),
    ("ix_favorites_post_id", "favorites", "post_id"),
    ("ix_leo_conversations_context_post_id", "leo_conversations", "context_post_id"),
    ("ix_leo_feedback_user_id", "leo_feedback", "user_id"),
    ("ix_leo_system_prompts_updated_by_id", "leo_system_prompts", "updated_by_id"),
    ("ix_notifications_actor_id", "notifications", "actor_id"),
    ("ix_notifications_comment_id", "notifications", "comment_id"),
    ("ix_notifications_post_id", "notifications", "post_id"),
    ("ix_post_tags_tag_id", "post_tags", "tag_id"),
    ("ix_posts_author_id", "posts", "author_id"),
    ("ix_posts_edited_by_id", "posts", "edited_by_id"),
    ("ix_posts_series_id", "posts", "series_id"),
    ("ix_ranking_configs_updated_by_id", "ranking_configs", "updated_by_id"),
    ("ix_reactions_user_id", "reactions", "user_id"),
    ("ix_reading_progress_post_id", "reading_progress", "post_id"),
    ("ix_recommendation_logs_user_id", "recommendation_logs", "user_id"),
)

# Частичные индексы. Рабочий набор у каждого из этих запросов — малая доля
# таблицы, и индекс по всей таблице растёт вместе с историей, а не с тем, что
# из неё читают.
_PARTIAL_INDEXES: tuple[tuple[str, str], ...] = (
    (
        "ix_posts_live",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_posts_live "
        "ON posts (published_at DESC) WHERE status = 'published'",
    ),
    (
        "ix_comments_pending",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_comments_pending "
        "ON comments (created_at DESC) WHERE status IN ('pending', 'spam')",
    ),
    (
        "ix_comments_post_roots",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_comments_post_roots "
        "ON comments (post_id, ups DESC, created_at) "
        "WHERE status = 'approved' AND parent_id IS NULL",
    ),
    (
        "ix_refresh_tokens_live",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_refresh_tokens_live "
        "ON refresh_tokens (user_id) WHERE revoked_at IS NULL",
    ),
    (
        "ix_login_codes_open",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_login_codes_open "
        "ON login_codes (user_id, created_at DESC) WHERE used_at IS NULL",
    ),
    (
        "ix_newsletter_active",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_newsletter_active "
        "ON newsletter_subscribers (created_at) "
        "WHERE is_confirmed AND unsubscribed_at IS NULL",
    ),
    (
        "ix_comment_attachments_unclaimed",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_comment_attachments_unclaimed "
        "ON comment_attachments (created_at) WHERE comment_id IS NULL",
    ),
)

# Сколько ждать блокировки, прежде чем сдаться. Ревизия, вставшая в очередь за
# долгим запросом, блокирует всё, что придёт следом: отказ громче и дешевле.
_LOCK_TIMEOUT = "5s"


def _create_concurrently(statements: Sequence[str]) -> None:
    """Строит индексы вне транзакции: CONCURRENTLY внутри неё запрещён."""
    with op.get_context().autocommit_block():
        for statement in statements:
            op.execute(sa.text(statement))


def _drop_concurrently(names: Sequence[str]) -> None:
    """Снимает индексы вне транзакции."""
    with op.get_context().autocommit_block():
        for name in names:
            op.execute(sa.text(f"DROP INDEX CONCURRENTLY IF EXISTS {name}"))


def upgrade() -> None:
    """Столбцы и таблицы — в транзакции, индексы — вне её."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))

    # --- Отзыв access-токенов ---
    op.add_column(
        "users",
        sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"),
    )

    # --- Одноразовая ссылка входа ---
    op.create_table(
        "magic_links",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("jti", sa.String(length=36), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"),
                  nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name=op.f("fk_magic_links_user_id_users"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_magic_links")),
    )
    op.create_index(op.f("ix_magic_links_created_at"), "magic_links", ["created_at"])
    op.create_index(op.f("ix_magic_links_jti"), "magic_links", ["jti"], unique=True)
    op.create_index("ix_magic_links_user_active", "magic_links", ["user_id", "used_at"])

    # --- Отдельный токен подтверждения подписки ---
    op.add_column(
        "newsletter_subscribers",
        sa.Column("confirm_token", sa.String(length=64), nullable=True),
    )
    op.create_unique_constraint(
        op.f("uq_newsletter_subscribers_confirm_token"),
        "newsletter_subscribers",
        ["confirm_token"],
    )

    # --- След редакционной правки ---
    op.add_column("posts", sa.Column("edited_by_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_posts_edited_by_id_users"),
        "posts", "users", ["edited_by_id"], ["id"], ondelete="SET NULL",
    )

    # --- Вложение существует до комментария ---
    op.alter_column("comment_attachments", "comment_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column("comment_attachments", sa.Column("uploaded_by_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_comment_attachments_uploaded_by_id_users"),
        "comment_attachments", "users", ["uploaded_by_id"], ["id"], ondelete="SET NULL",
    )

    # --- Уникальность и поиск по нормализованному адресу ---
    _create_concurrently(
        [
            "CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS ix_users_email_lower_new "
            "ON users (lower(email))",
        ],
    )
    op.execute(sa.text("DROP INDEX IF EXISTS ix_users_email_lower"))
    op.execute(sa.text("ALTER INDEX ix_users_email_lower_new RENAME TO ix_users_email_lower"))

    _create_concurrently(
        [
            f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {name} ON {table} ({column})"
            for name, table, column in _FK_INDEXES
        ],
    )
    _create_concurrently([statement for _, statement in _PARTIAL_INDEXES])


def downgrade() -> None:
    """Снимает всё, что добавила ревизия."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))

    _drop_concurrently([name for name, _ in _PARTIAL_INDEXES])
    _drop_concurrently([name for name, _, _ in _FK_INDEXES])

    op.execute(sa.text("DROP INDEX IF EXISTS ix_users_email_lower"))
    op.create_index("ix_users_email_lower", "users", ["email"], unique=True)

    op.drop_constraint(
        op.f("fk_comment_attachments_uploaded_by_id_users"),
        "comment_attachments",
        type_="foreignkey",
    )
    op.drop_column("comment_attachments", "uploaded_by_id")
    op.alter_column("comment_attachments", "comment_id", existing_type=sa.Uuid(), nullable=False)

    op.drop_constraint(op.f("fk_posts_edited_by_id_users"), "posts", type_="foreignkey")
    op.drop_column("posts", "edited_by_id")

    op.drop_constraint(
        op.f("uq_newsletter_subscribers_confirm_token"),
        "newsletter_subscribers",
        type_="unique",
    )
    op.drop_column("newsletter_subscribers", "confirm_token")

    op.drop_index("ix_magic_links_user_active", table_name="magic_links")
    op.drop_index(op.f("ix_magic_links_jti"), table_name="magic_links")
    op.drop_index(op.f("ix_magic_links_created_at"), table_name="magic_links")
    op.drop_table("magic_links")

    op.drop_column("users", "token_version")
