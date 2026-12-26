"""Что автогенератор Alembic обязан видеть, а что — нет.

Правило живёт отдельным модулем, потому что нужно двоим: `env.py` применяет
его при генерации ревизий, а тест сверки схемы с моделями — при сравнении.
Импортировать `env.py` из теста нельзя: он выполняется внутри Alembic и на
первой же строке обращается к `context`, которого вне запуска не существует.
Разъехавшиеся копии одного правила дали бы тесту, который проходит, и
автогенератор, который всё равно предлагает лишнее.
"""

# Схемы, которые PostgreSQL и расширения ведут сами.
_SYSTEM_PREFIXES = ("pg_", "sql_")

# Таблицы чекпоинтера LangGraph. Их схему ведёт библиотека, а не наши модели:
# ревизия 0017 лишь запускает её собственные миграции в известный момент.
# Без этого исключения автогенератор на каждой сверке предлагал бы их удалить —
# то есть предлагал бы стереть состояние прерванных ходов агента.
_EXTERNAL_TABLES = frozenset(
    {
        "checkpoints",
        "checkpoint_blobs",
        "checkpoint_writes",
        "checkpoint_migrations",
    },
)


def include_object(
    obj: object,  # noqa: ARG001
    name: str | None,
    type_: str,
    reflected: bool,  # noqa: ARG001
    compare_to: object,  # noqa: ARG001
) -> bool:
    """Исключает служебные таблицы расширений из сравнения и автогенерации."""
    if type_ == "table" and name is not None:
        return not name.startswith(_SYSTEM_PREFIXES) and name not in _EXTERNAL_TABLES
    return True
