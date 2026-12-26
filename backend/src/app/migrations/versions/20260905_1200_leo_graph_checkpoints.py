"""leo graph checkpoints

Таблицы чекпоинтера LangGraph: `checkpoints`, `checkpoint_blobs`,
`checkpoint_writes` и журнал их собственных ревизий `checkpoint_migrations`.

DDL берётся у библиотеки, а не переписывается здесь. Формат чекпоинта —
её внутреннее дело, и своя копия схемы разошлась бы с ней на первом же
обновлении, причём молча: сломалось бы возобновление прерванного хода, а не
сборка.

Ревизия делает то же, что делает `setup()` у чекпоинтера, но в известный
момент и от роли, которая имеет право на DDL. Вызывать `setup()` при старте
приложения нельзя: это гонка между репликами и право приложения менять схему.

Цикл возобновляемый — он продолжает с той ревизии библиотеки, что записана в
`checkpoint_migrations`. Когда LangGraph добавит свои новые, их подхватит новая
ревизия Alembic с ровно этим же телом; повторный прогон по уже применённым
ничего не делает.

Всё идёт вне транзакции: три ревизии библиотеки строят индексы CONCURRENTLY, а
такой индекс в транзакционном блоке не строится вовсе.

Revision ID: 0017_leo_graph_checkpoints
Revises: 0016_schema_drift_repair
Create Date: 2026-09-05 12:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from langgraph.checkpoint.postgres.base import MIGRATIONS

revision: str = "0017_leo_graph_checkpoints"
down_revision: str | Sequence[str] | None = "0016_schema_drift_repair"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Таблицы чекпоинтера в порядке, обратном созданию: `checkpoint_migrations`
# снимается последней, потому что по ней определяется, что применено.
_TABLES: tuple[str, ...] = (
    "checkpoint_writes",
    "checkpoint_blobs",
    "checkpoints",
    "checkpoint_migrations",
)

_LATEST = "SELECT v FROM checkpoint_migrations ORDER BY v DESC LIMIT 1"


def upgrade() -> None:
    """Доводит схему чекпоинтера до той, которую ждёт установленная библиотека."""
    with op.get_context().autocommit_block():
        connection = op.get_bind()
        # Журнал ревизий заводится первым: по нему и считается, с чего продолжать.
        connection.execute(sa.text(MIGRATIONS[0]))
        current = connection.execute(sa.text(_LATEST)).scalar()
        applied = -1 if current is None else int(current)

        for version in range(applied + 1, len(MIGRATIONS)):
            connection.execute(sa.text(MIGRATIONS[version]))
            connection.execute(
                sa.text("INSERT INTO checkpoint_migrations (v) VALUES (:version)"),
                {"version": version},
            )


def downgrade() -> None:
    """Убирает таблицы чекпоинтера вместе с сохранёнными ходами."""
    with op.get_context().autocommit_block():
        connection = op.get_bind()
        for table in _TABLES:
            connection.execute(sa.text(f"DROP TABLE IF EXISTS {table}"))
