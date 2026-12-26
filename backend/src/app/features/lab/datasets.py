"""Каталог учебных наборов данных.

Идентификаторы совпадают с теми, что уже знает фронтенд
(`frontend/src/features/lab/api/mock/datasets/index.ts`): по ним собраны
задания на витрине, и разойтись им нельзя — задание с неизвестным набором
перестанет открываться.

Пока учебный PostgreSQL и озеро не подняты, наружу уходит карточка набора без
таблиц. Так обзор данных продолжает рисоваться, а причина пустоты видна
читателю в оговорках, а не подразумевается. Состав таблиц приедет из
`information_schema`, состав файлов — из футеров parquet: выдумывать схему,
которую потом придётся переписывать, незачем.
"""

from typing import Final

from app.core.errors import NotFoundError
from app.features.lab.dataset_schemas import DatasetSchema, DatasetSummary

SQL_COURSES: Final = ["sql-basics", "sql-analytics"]

CATALOGUE: Final[tuple[DatasetSummary, ...]] = (
    DatasetSummary(
        id="dvdrental",
        title="Кинопрокат (dvdrental)",
        kind="postgres",
        engine="PostgreSQL 16",
        note="Прокат фильмов: каталог, копии, аренда, покупатели и их страны.",
        courses=SQL_COURSES,
    ),
    DatasetSummary(
        id="pagila",
        title="Pagila",
        kind="postgres",
        engine="PostgreSQL 16",
        note="Порт Sakila на PostgreSQL. Схема совпадает с кинопрокатом.",
        courses=SQL_COURSES,
    ),
    DatasetSummary(
        id="northwind",
        title="Northwind",
        kind="postgres",
        engine="PostgreSQL 16",
        note="Классическая база оптовой торговли: заказы, товары, поставщики, сотрудники.",
        courses=SQL_COURSES,
    ),
    DatasetSummary(
        id="adventureworks",
        title="AdventureWorks",
        kind="postgres",
        engine="PostgreSQL 16",
        note="Крупная витрина производства и продаж: подходит для оконных функций и витрин.",
        courses=["sql-analytics"],
    ),
    DatasetSummary(
        id="chinook",
        title="Chinook",
        kind="postgres",
        engine="PostgreSQL 16",
        note="Музыкальный магазин: треки, альбомы, счета и позиции продаж.",
        courses=["sql-basics"],
    ),
    DatasetSummary(
        id="employees",
        title="Employees",
        kind="postgres",
        engine="PostgreSQL 16",
        note="База кадров с историей: зарплаты и должности хранятся интервалами дат.",
        courses=["sql-analytics"],
    ),
    DatasetSummary(
        id="online_retail",
        title="Online Retail",
        kind="postgres",
        engine="PostgreSQL 17",
        note=(
            "Транзакции британского интернет-магазина подарков за год: "
            "чеки, позиции, покупатели и страны. Основа разборов по сегментации и когортам."
        ),
        courses=["sql-analytics", "analytics"],
    ),
    DatasetSummary(
        id="online_retail_ii",
        title="Online Retail II",
        kind="postgres",
        engine="PostgreSQL 17",
        note=(
            "Тот же магазин за два года вместо одного: двадцать четыре месячные когорты. "
            "Столько нужно, чтобы у кривой удержания стало видно плато."
        ),
        courses=["sql-analytics", "analytics"],
    ),
    DatasetSummary(
        id="clickstream",
        title="Клик-поток интернет-магазина",
        kind="postgres",
        engine="PostgreSQL 17",
        note=(
            "Сессии магазина одежды с порядком кликов внутри каждой: "
            "настоящая последовательность шагов для разбора воронки."
        ),
        courses=["sql-analytics", "analytics"],
    ),
    DatasetSummary(
        id="online_shoppers",
        title="Сессии с исходом",
        kind="postgres",
        engine="PostgreSQL 17",
        note=(
            "Сессии магазина с признаками и отметкой о покупке: "
            "конверсия, источники трафика и размеры выборок для интервалов."
        ),
        courses=["sql-analytics", "analytics"],
    ),
    DatasetSummary(
        id="lab-lake",
        title="Учебное озеро данных",
        kind="s3",
        engine="PySpark 3.5 · S3",
        note="Бакет с учебными файлами: такси, события магазина и логи.",
        courses=["pyspark"],
    ),
)

# Наборы, поднятые на стенде. Имя базы в учебном PostgreSQL совпадает с
# идентификатором набора: искать соответствие в третьем месте незачем.
# Остальные объявлены в каталоге и честно отвечают, что не подключены, —
# пустая база выглядела бы рабочей.
LOADED: Final[frozenset[str]] = frozenset(
    {"dvdrental", "pagila", "online_retail", "online_retail_ii", "clickstream", "online_shoppers"}
)

# Особенности набора: то, чего не видно в схеме, но что меняет запрос.
# Живут в коде, а не в базе: это редакторский текст, а не свойство таблиц.
CAVEATS: Final[dict[str, list[str]]] = {
    "dvdrental": [
        "Учебный срез: строк меньше, чем в настоящей базе, но связи и типы те же.",
        "Год выпуска фильма живёт в film.release_year; у проката своей даты выпуска нет.",
        (
            "Страна относится к покупателю, а не к фильму: "
            "цепочка rental → customer → address → city → country."
        ),
    ],
}
CAVEATS["pagila"] = CAVEATS["dvdrental"]

CAVEATS["online_retail"] = [
    "Одна строка — позиция чека, а не заказ: число заказов считается по invoice_no.",
    "Отмена помечена префиксом C в invoice_no и несёт отрицательное quantity.",
    "У четверти строк нет customer_id: это продажи без привязки к покупателю, а не мусор.",
    "Цены в фунтах стерлингов; период — с 1 декабря 2010 по 9 декабря 2011 года.",
]

CAVEATS["online_retail_ii"] = [
    *CAVEATS["online_retail"],
    (
        "Первый лист источника обрезан по 30 ноября 2010 года: "
        "его хвост дублирует начало второго листа, 22 523 строки за девять дней."
    ),
]

CAVEATS["clickstream"] = [
    "Одна строка — клик, шаг внутри сессии задан click_order.",
    (
        "Идентификатора покупателя между сессиями нет — только session_id. "
        "Поэтому воронка здесь считается по сессиям, а не по людям."
    ),
    "Отметки о покупке в наборе нет: воронка строится по глубине сессии.",
    "Страна, категория и цвет приехали кодами; расшифровка — в описании источника.",
    "event_date собран из года, месяца и дня источника: три числа в каждом запросе не нужны.",
]

CAVEATS["online_shoppers"] = [
    "Одна строка — сессия, а не пользователь: одно лицо могло прийти несколько раз.",
    "revenue — покупка в этой сессии; это и есть числитель конверсии.",
    "Источник трафика, браузер и регион приехали кодами без расшифровки.",
    "Десять месяцев без января и апреля: сравнивать месяцы подряд нельзя.",
]

# Оговорка о том, почему схема пуста. Разная для базы и для озера: источник
# знаний у них тоже разный.
_PENDING: Final[dict[str, str]] = {
    "postgres": (
        "Состав таблиц приезжает вместе с учебным PostgreSQL: "
        "он читается из information_schema, а не описывается руками."
    ),
    "s3": (
        "Состав файлов приезжает вместе с учебным озером: "
        "схема читается из футеров parquet, а не описывается руками."
    ),
}


def summaries(course: str | None = None) -> list[DatasetSummary]:
    """Карточки наборов, доступных курсу. Без курса — весь каталог."""
    return [item for item in CATALOGUE if course is None or course in item.courses]


def find(dataset_id: str) -> DatasetSummary | None:
    """Карточка набора по идентификатору."""
    return next((item for item in CATALOGUE if item.id == dataset_id), None)


def require(dataset_id: str) -> DatasetSummary:
    """Карточка набора или отказ: набора с таким именем в каталоге нет."""
    summary = find(dataset_id)
    if summary is None:
        raise NotFoundError(f"Набор данных «{dataset_id}» не подключён")
    return summary


def caveats_of(dataset_id: str) -> list[str]:
    """Особенности набора; у ещё не поднятых — объяснение пустой схемы."""
    return CAVEATS.get(dataset_id, [])


def pending_schema(summary: DatasetSummary) -> DatasetSchema:
    """Описание набора, который ещё не подняли.

    Таблицы, связи и файлы пусты, а причина лежит в оговорках. Пустой список
    честнее выдуманного состава: по выдумке агент построил бы JOIN к
    несуществующей таблице.
    """
    return DatasetSchema(**summary.model_dump(), caveats=[_PENDING[summary.kind]])
