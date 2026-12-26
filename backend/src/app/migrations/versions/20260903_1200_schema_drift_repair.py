"""schema drift repair

Три расхождения между схемой и моделями, найденные сверкой автогенератора.
Каждое из них работало «почти правильно», поэтому не проявлялось до сих пор.

1. `posts.content_updated_at` объявлен в модели как `UtcDateTime(timezone=True)`,
   а в базе создан обычным `timestamp` — без часового пояса. Приложение пишет
   в него осведомлённое о поясе значение: PostgreSQL молча отбрасывает
   смещение, и обратно приходит наивное время, которое всё остальное в системе
   считает временем UTC. Пока сервер живёт в UTC, разница не видна; в любой
   другой зоне дата содержательной правки уезжает на величину смещения, а
   именно она попадает в `dateModified` разметки и в карту сайта.

2. `post_slug_history.created_at` и `redirects.created_at` — обе таблицы взяли
   `TimestampMixin`, который объявляет индекс по `created_at`, но ревизии,
   создавшие эти таблицы, индекс не завели. Обе читаются с сортировкой по дате
   в админке.

Индексы строятся CONCURRENTLY вне транзакции по той же причине, что и в
предыдущей ревизии: обычный CREATE INDEX останавливает запись в таблицу на всё
время построения.

Revision ID: 0016_schema_drift_repair
Revises: 0015_security_and_indexes
Create Date: 2026-09-03 12:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016_schema_drift_repair"
down_revision: str | Sequence[str] | None = "0015_security_and_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Индексы по дате создания, недостающие у таблиц с TimestampMixin.
_CREATED_AT_INDEXES: tuple[tuple[str, str], ...] = (
    ("ix_post_slug_history_created_at", "post_slug_history"),
    ("ix_redirects_created_at", "redirects"),
)

# Сколько ждать блокировки, прежде чем сдаться: ревизия, вставшая в очередь за
# долгим запросом, блокирует всё, что придёт следом.
_LOCK_TIMEOUT = "5s"


def upgrade() -> None:
    """Приводит тип метки и достраивает индексы."""
    # Существующие значения хранились как локальное время сервера, а сервер
    # работает в UTC — поэтому пояс проставляется явным AT TIME ZONE 'UTC', а
    # не подразумеваемым преобразованием по настройке сеанса.
    op.execute(
        sa.text(
            "ALTER TABLE posts ALTER COLUMN content_updated_at "
            "TYPE timestamptz USING content_updated_at AT TIME ZONE 'UTC'"
        )
    )

    with op.get_context().autocommit_block():
        connection = op.get_bind()
        connection.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
        for name, table in _CREATED_AT_INDEXES:
            connection.execute(
                sa.text(
                    f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {name} ON {table} (created_at)"
                )
            )


def downgrade() -> None:
    """Возвращает тип без пояса и снимает индексы."""
    with op.get_context().autocommit_block():
        connection = op.get_bind()
        connection.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
        for name, _ in _CREATED_AT_INDEXES:
            connection.execute(sa.text(f"DROP INDEX CONCURRENTLY IF EXISTS {name}"))

    op.execute(
        sa.text(
            "ALTER TABLE posts ALTER COLUMN content_updated_at "
            "TYPE timestamp USING content_updated_at AT TIME ZONE 'UTC'"
        )
    )
