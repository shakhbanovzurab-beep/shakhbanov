"""lab exercises

Таблица учебных заданий и первые пять заданий в ней.

До этой ревизии заданий в базе не было вовсе: они жили в моке фронтенда
вместе с эталонными решениями и правилами проверки. Мок попадал в сборку —
в собранном чанке лежали готовые ответы на каждое задание, — а проверка на
сервере отвечала «ещё не настроена» на любое решение. То есть эталон был
доступен всем, а проверки не было ни для кого.

Содержимое заданий вписано в саму ревизию, а не импортируется из кода
приложения. Это разовая загрузка, и она обязана остаться такой, какой её
применили: константа в приложении меняется, применённая миграция — нет.

Revision ID: 0019_lab_exercises
Revises: 0018_feedback_messages
Create Date: 2026-09-05 16:00

"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019_lab_exercises"
down_revision: str | Sequence[str] | None = "0018_feedback_messages"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL_ACTORS_SOLUTION = """SELECT
    a.first_name,
    a.last_name,
    COUNT(*) AS rentals
FROM actor a
JOIN film_actor fa ON fa.actor_id = a.actor_id
JOIN film f ON f.film_id = fa.film_id
JOIN inventory i ON i.film_id = f.film_id
JOIN rental r ON r.inventory_id = i.inventory_id
JOIN customer c ON c.customer_id = r.customer_id
JOIN address ad ON ad.address_id = c.address_id
JOIN city ci ON ci.city_id = ad.city_id
JOIN country co ON co.country_id = ci.country_id
WHERE f.release_year = 1977
  AND co.country = 'Brazil'
GROUP BY a.actor_id, a.first_name, a.last_name
ORDER BY rentals DESC, a.last_name
LIMIT 5"""

SQL_RATINGS_SOLUTION = """SELECT
    rating,
    COUNT(*) AS films,
    ROUND(AVG(length), 1) AS avg_length
FROM film
GROUP BY rating
ORDER BY films DESC"""

PY_BASKET_SOLUTION = '''orders = [1290, 450, 780, 2340, 990, 310, 1875, 640]

average = round(sum(orders) / len(orders), 2)
expensive = [amount for amount in orders if amount > average]

print("Средний чек:", average)
print("Дороже среднего:", len(expensive))'''

PY_WORDS_SOLUTION = '''text = "данные это новая нефть данные требуют модели модели требуют данные"

counts = {}
for word in text.lower().split():
    counts[word] = counts.get(word, 0) + 1

pairs = [(count, word) for word, count in counts.items()]
pairs = sorted(pairs)
pairs.reverse()

for count, word in pairs[0:3]:
    print(word, "—", count)'''

SPARK_TAXI_SOLUTION = '''from pyspark.sql import functions as F

trips = spark.read.parquet("s3a://lab-datasets/taxi/trips/")

result = (trips
    .filter("passenger_count >= 2")
    .groupBy("payment_type")
    .agg(F.avg("fare_amount").alias("avg_fare"))
    .orderBy(F.desc("avg_fare")))

result.show()'''

EXERCISES: tuple[dict[str, Any], ...] = (
    {
        "slug": "sql-actors-1977-brazil",
        "language": "sql",
        "title": "Актёры проката 1977 года в Бразилии",
        "statement": (
            "В прокате есть фильмы разных лет и покупатели из разных стран.\n\n"
            "Напишите запрос, который определит, кто из актёров чаще всего снимался "
            "в фильмах 1977 года выпуска, которые брали напрокат покупатели из Бразилии."
        ),
        "requirements": [
            "Верните имя и фамилию актёра и число прокатов.",
            "Учитывайте только фильмы с release_year = 1977.",
            "Страна определяется покупателем: rental → customer → address → city → country.",
            "Отсортируйте по убыванию числа прокатов и оставьте первую пятёрку.",
        ],
        "starter_code": (
            "-- Соедините актёров с фильмами, копиями, прокатами и странами покупателей.\n"
            "SELECT\n    a.first_name,\n    a.last_name\nFROM actor a\n"
        ),
        "dataset_id": "dvdrental",
        "hints": [
            "Между актёром и фильмом стоит таблица film_actor: без неё связи нет.",
            "От фильма к прокату ведёт inventory: одна строка — одна копия в магазине.",
            "Страна лежит в конце цепочки customer → address → city → country.",
            "Считать прокаты нужно после группировки по актёру: COUNT(*) с GROUP BY.",
        ],
        "timeout_ms": 5000,
        "course": "sql-basics",
        "position": 1,
        "solution": SQL_ACTORS_SOLUTION,
        "order_matters": True,
        "rules": [
            {
                "id": "year",
                "label": "Фильтр по 1977 году",
                "detail": "В запросе нет условия на release_year.",
                "mentions": ["release_year"],
                "contains": ["1977"],
            },
            {
                "id": "country",
                "label": "Фильтр по Бразилии",
                "detail": "Не видно условия на страну покупателя.",
                "mentions": [],
                "contains": ["brazil"],
            },
            {
                "id": "group",
                "label": "Группировка по актёру",
                "detail": "Без GROUP BY посчитать прокаты по актёрам нельзя.",
                "mentions": ["group by"],
                "contains": [],
            },
            {
                "id": "limit",
                "label": "Первая пятёрка",
                "detail": "Задание просит оставить пять строк — добавьте LIMIT.",
                "mentions": ["limit"],
                "contains": [],
            },
        ],
        "hint": (
            "Проверьте цепочку соединений: actor → film_actor → film → inventory → "
            "rental → customer → address → city → country."
        ),
    },
    {
        "slug": "sql-films-per-rating",
        "language": "sql",
        "title": "Каталог по возрастным рейтингам",
        "statement": (
            "Разберитесь, как устроен каталог: сколько в нём фильмов каждого рейтинга "
            "и какова их средняя длительность."
        ),
        "requirements": [
            "Верните рейтинг, число фильмов и среднюю длительность.",
            "Среднюю длительность округлите до одного знака.",
            "Отсортируйте по числу фильмов по убыванию.",
        ],
        "starter_code": "SELECT rating\nFROM film\n",
        "dataset_id": "dvdrental",
        "hints": [
            "Нужны COUNT(*) и AVG(length) вместе с GROUP BY rating.",
            "Округление — ROUND(AVG(length), 1).",
        ],
        "timeout_ms": None,
        "course": "sql-basics",
        "position": 2,
        "solution": SQL_RATINGS_SOLUTION,
        "order_matters": True,
        "rules": [
            {
                "id": "group",
                "label": "Группировка по рейтингу",
                "detail": "Нет GROUP BY rating.",
                "mentions": ["group by", "rating"],
                "contains": [],
            },
            {
                "id": "avg",
                "label": "Средняя длительность",
                "detail": "Не вижу AVG(length).",
                "mentions": ["avg"],
                "contains": [],
            },
            {
                "id": "round",
                "label": "Округление до одного знака",
                "detail": "Средняя длительность не округлена.",
                "mentions": ["round"],
                "contains": [],
            },
        ],
        "hint": "Сгруппируйте по rating и посчитайте две агрегатные функции сразу.",
    },
    {
        "slug": "py-basket-stats",
        "language": "python",
        "title": "Средний чек и дорогие покупки",
        "statement": (
            "В списке `orders` лежат суммы заказов за день.\n\n"
            "Посчитайте средний чек и выведите, сколько заказов оказались дороже среднего."
        ),
        "requirements": [
            "Средний чек округлите до двух знаков и напечатайте строкой «Средний чек: X».",
            "Ниже напечатайте «Дороже среднего: N» — число таких заказов.",
            "Не меняйте исходный список.",
        ],
        "starter_code": (
            "orders = [1290, 450, 780, 2340, 990, 310, 1875, 640]\n\n"
            "# посчитайте средний чек и число заказов дороже него\n"
        ),
        "dataset_id": None,
        "hints": [
            "Средний чек — это sum(orders) / len(orders).",
            "Округление до двух знаков делает round(значение, 2).",
            "Заказы дороже среднего удобно отобрать генератором списка с условием.",
        ],
        "timeout_ms": None,
        "course": "python-basics",
        "position": 3,
        "solution": PY_BASKET_SOLUTION,
        "order_matters": True,
        "rules": [
            {
                "id": "average",
                "label": "Средний чек посчитан",
                "detail": "В коде нет ни sum(), ни деления на len().",
                "mentions": ["sum", "len"],
                "contains": [],
            },
            {
                "id": "round",
                "label": "Округление до двух знаков",
                "detail": "Средний чек не округлён.",
                "mentions": ["round"],
                "contains": [],
            },
        ],
        "hint": (
            "Сравните каждый заказ со средним и посчитайте, сколько раз сравнение "
            "оказалось истинным."
        ),
    },
    {
        "slug": "py-word-count",
        "language": "python",
        "title": "Частота слов в тексте",
        "statement": (
            "В переменной `text` лежит строка.\n\n"
            "Посчитайте, сколько раз встречается каждое слово, и напечатайте три самых "
            "частых в формате «слово — число»."
        ),
        "requirements": [
            "Слова считайте без учёта регистра.",
            "Напечатайте ровно три строки, самое частое слово первым.",
        ],
        "starter_code": (
            'text = "данные это новая нефть данные требуют модели модели требуют данные"\n\n'
            "# посчитайте частоты и выведите тройку лидеров\n"
        ),
        "dataset_id": None,
        "hints": [
            "text.lower().split() разбивает строку на слова.",
            "Счётчик удобно хранить словарём: word_counts.get(word, 0) + 1.",
            "sorted() умеет сортировать список пар — сравните вторые элементы.",
        ],
        "timeout_ms": None,
        "course": "python-basics",
        "position": 4,
        "solution": PY_WORDS_SOLUTION,
        "order_matters": True,
        "rules": [
            {
                "id": "split",
                "label": "Текст разобран на слова",
                "detail": "Не вижу split().",
                "mentions": ["split"],
                "contains": [],
            },
            {
                "id": "lower",
                "label": "Регистр не важен",
                "detail": "Приведите слова к нижнему регистру.",
                "mentions": ["lower"],
                "contains": [],
            },
        ],
        "hint": "Считайте в словарь, потом отсортируйте пары по числу и возьмите первые три.",
    },
    {
        "slug": "spark-taxi-fare",
        "language": "pyspark",
        "title": "Средний тариф по способу оплаты",
        "statement": (
            "В озере лежит датасет поездок такси.\n\n"
            "Прочитайте его и посчитайте средний тариф по способу оплаты — только для "
            "поездок, где пассажиров было двое и больше."
        ),
        "requirements": [
            "Читайте s3a://lab-datasets/taxi/trips/.",
            "Оставьте поездки с passenger_count >= 2.",
            "Сгруппируйте по payment_type и посчитайте средний fare_amount.",
            "Отсортируйте по убыванию среднего тарифа и покажите результат.",
        ],
        "starter_code": (
            "from pyspark.sql import functions as F\n\n"
            'trips = spark.read.parquet("s3a://lab-datasets/taxi/trips/")\n\n'
            "# отфильтруйте, сгруппируйте и покажите результат\n"
        ),
        "dataset_id": "lab-lake",
        "hints": [
            'Фильтр записывается как .filter("passenger_count >= 2").',
            'После .groupBy("payment_type") нужен .agg(F.avg("fare_amount").alias("avg_fare")).',
            'Сортировка по убыванию — .orderBy(F.desc("avg_fare")), показ — .show().',
        ],
        "timeout_ms": 20000,
        "course": "pyspark",
        "position": 5,
        "solution": SPARK_TAXI_SOLUTION,
        "order_matters": True,
        "rules": [
            {
                "id": "filter",
                "label": "Фильтр по пассажирам",
                "detail": "Не вижу фильтра по passenger_count.",
                "mentions": [],
                "contains": ["passenger_count"],
            },
            {
                "id": "group",
                "label": "Группировка по способу оплаты",
                "detail": "Нет группировки по payment_type.",
                "mentions": [],
                "contains": ["groupby", "payment_type"],
            },
            {
                "id": "avg",
                "label": "Средний тариф",
                "detail": "Не вижу среднего по fare_amount.",
                "mentions": [],
                "contains": ["avg|mean", "fare_amount"],
            },
            {
                "id": "show",
                "label": "Результат показан",
                "detail": "Добавьте .show(), иначе Spark ничего не посчитает.",
                "mentions": [],
                "contains": ["show"],
            },
        ],
        "hint": "Spark ленив: пока не вызван .show(), план не выполняется и результата не будет.",
    },
)


def upgrade() -> None:
    """Заводит таблицу заданий и загружает первые пять."""
    table = op.create_table(
        "lab_exercises",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("slug", sa.String(length=128), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("requirements", postgresql.JSONB(), nullable=False),
        sa.Column("starter_code", sa.Text(), nullable=False),
        sa.Column("dataset_id", sa.String(length=64), nullable=True),
        sa.Column("hints", postgresql.JSONB(), nullable=False),
        sa.Column("timeout_ms", sa.Integer(), nullable=True),
        sa.Column("course", sa.String(length=128), nullable=True),
        sa.Column("article_slug", sa.String(length=200), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_public", sa.Boolean(), nullable=False),
        sa.Column("solution", sa.Text(), nullable=False),
        sa.Column("order_matters", sa.Boolean(), nullable=False),
        sa.Column("rules", postgresql.JSONB(), nullable=False),
        sa.Column("hint", sa.Text(), nullable=False),
    )
    op.create_index("ix_lab_exercises_slug", "lab_exercises", ["slug"], unique=True)
    op.create_index("ix_lab_exercises_course", "lab_exercises", ["course"])
    op.create_index("ix_lab_exercises_article_slug", "lab_exercises", ["article_slug"])
    op.create_index("ix_lab_exercises_is_public", "lab_exercises", ["is_public"])
    op.create_index("ix_lab_exercises_created_at", "lab_exercises", ["created_at"])

    # Идентификаторы и метки времени считаются здесь, а не выражением SQL:
    # `bulk_insert` подставляет значения, а не исполняет выражения, и
    # `gen_random_uuid()` уехал бы в столбец строкой.
    now = datetime.now(UTC)
    op.bulk_insert(
        table,
        [
            {
                "id": uuid4(),
                "created_at": now,
                "updated_at": now,
                "article_slug": None,
                "is_public": True,
                **exercise,
            }
            for exercise in EXERCISES
        ],
    )


def downgrade() -> None:
    """Убирает таблицу заданий вместе с их содержимым."""
    op.drop_table("lab_exercises")
