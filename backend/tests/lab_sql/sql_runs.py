"""Запросы к учебному кластеру: эталонный, запрещённые и разбор результата."""

from typing import Final

from app.features.lab.execution.sql import PostgresLabRunner
from app.features.lab.outputs import ErrorOutput, TableOutput
from app.features.lab.schemas import ExecuteRequest, ExecutionResult

# Эталонное решение задания с витрины. Оно же — проверка того, что учебные
# данные на месте: против настоящего дампа dvdrental этот запрос вернул бы
# пусто, потому что там нет ни 1977 года, ни бразильских покупателей.
SHOWCASE_QUERY: Final = """
SELECT a.first_name, a.last_name, COUNT(*) AS rentals
FROM actor a
JOIN film_actor fa ON fa.actor_id = a.actor_id
JOIN film f ON f.film_id = fa.film_id
JOIN inventory i ON i.film_id = f.film_id
JOIN rental r ON r.inventory_id = i.inventory_id
JOIN customer c ON c.customer_id = r.customer_id
JOIN address ad ON ad.address_id = c.address_id
JOIN city ci ON ci.city_id = ad.city_id
JOIN country co ON co.country_id = ci.country_id
WHERE f.release_year = 1977 AND co.country = 'Brazil'
GROUP BY a.actor_id, a.first_name, a.last_name
ORDER BY rentals DESC, a.last_name
LIMIT 5
"""

WRITES: Final = [
    ("INSERT INTO country (country_id, country) VALUES (99, 'X')", "вставка"),
    ("UPDATE film SET title = 'x'", "изменение"),
    ("DELETE FROM rental", "удаление"),
    ("TRUNCATE rental", "очистка"),
    ("DROP TABLE rental", "удаление таблицы"),
    ("CREATE TABLE evil (x int)", "создание таблицы"),
    ("CREATE TEMP TABLE t AS SELECT 1", "временная таблица"),
    ("ALTER TABLE film ADD COLUMN evil int", "правка схемы"),
    ("ALTER TABLE film OWNER TO lab_reader", "присвоение таблицы"),
]


async def run(
    runner: PostgresLabRunner,
    code: str,
    *,
    dataset: str | None = "dvdrental",
    timeout_ms: int | None = None,
) -> ExecutionResult:
    """Выполняет запрос через исполнитель."""
    return await runner.run(
        ExecuteRequest(
            language="sql",
            code=code,
            dataset_id=dataset,
            timeout_ms=timeout_ms,
        ),
        "a:проверка",
    )


def table_of(result: ExecutionResult) -> TableOutput:
    """Табличный вывод результата."""
    output = result.outputs[0]
    assert isinstance(output, TableOutput)
    return output


def error_of(result: ExecutionResult) -> ErrorOutput:
    """Ошибка результата."""
    output = result.outputs[0]
    assert isinstance(output, ErrorOutput)
    return output
