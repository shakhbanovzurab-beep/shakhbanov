"""Английский текст каталога учебных наборов.

Каталог (`datasets.py`) написан по-русски: названия, пояснения и оговорки —
редакторский текст. Английский читатель получает свою версию того же текста,
а не русскую: Leo пересказывает карточку набора словами, и русская оговорка
в английском ответе — та же утечка чужой языковой версии, что и русская
статья.

Версия держится по идентификатору набора. Набора, которого здесь нет,
английский читатель видит без пояснений, но не по-русски: строка с
кириллицей отбрасывается — пустое пояснение честнее чужого языка.
"""

import re
from typing import Final

from app.features.lab import datasets
from app.features.lab.dataset_schemas import DatasetSchema, DatasetSummary
from app.shared.enums import Locale

_CYRILLIC = re.compile(r"[А-Яа-яЁё]")

# Название и пояснение карточки.
CARDS_EN: Final[dict[str, tuple[str, str]]] = {
    "dvdrental": (
        "DVD rental (dvdrental)",
        "Film rental: catalogue, copies, rentals, customers and their countries.",
    ),
    "pagila": ("Pagila", "A port of Sakila to PostgreSQL. The schema matches DVD rental."),
    "northwind": (
        "Northwind",
        "The classic wholesale database: orders, products, suppliers, employees.",
    ),
    "adventureworks": (
        "AdventureWorks",
        "A large manufacturing and sales mart: good for window functions and marts.",
    ),
    "chinook": ("Chinook", "A music store: tracks, albums, invoices and invoice lines."),
    "employees": (
        "Employees",
        "An HR database with history: salaries and titles are stored as date ranges.",
    ),
    "online_retail": (
        "Online Retail",
        (
            "A year of transactions of a UK online gift shop: invoices, lines, customers "
            "and countries. The basis of the segmentation and cohort walkthroughs."
        ),
    ),
    "online_retail_ii": (
        "Online Retail II",
        (
            "The same shop over two years instead of one: twenty-four monthly cohorts. "
            "That is what it takes for the retention curve to show its plateau."
        ),
    ),
    "clickstream": (
        "Online store clickstream",
        (
            "Sessions of a clothing store with the order of clicks inside each: "
            "a real sequence of steps for funnel analysis."
        ),
    ),
    "online_shoppers": (
        "Sessions with an outcome",
        (
            "Store sessions with features and a purchase flag: conversion, traffic "
            "sources and sample sizes for intervals."
        ),
    ),
    "lab-lake": ("Lab data lake", "A bucket of training files: taxi trips, store events and logs."),
}

_DVD: Final = [
    "A training cut: fewer rows than the real database, but the same relations and types.",
    "A film's release year lives in film.release_year; a rental has no release date of its own.",
    (
        "Country belongs to the customer, not to the film: rental → customer → address → city "
        "→ country."
    ),
]
_RETAIL: Final = [
    "One row is an invoice line, not an order: count orders by invoice_no.",
    "A cancellation has a C prefix in invoice_no and a negative quantity.",
    "A quarter of the rows have no customer_id: sales without a customer, not garbage.",
    "Prices are in pounds sterling; the period runs from 1 December 2010 to 9 December 2011.",
]

CAVEATS_EN: Final[dict[str, list[str]]] = {
    "dvdrental": _DVD,
    "pagila": _DVD,
    "online_retail": _RETAIL,
    "online_retail_ii": [
        *_RETAIL,
        (
            "The first sheet of the source is cut at 30 November 2010: its tail duplicates the "
            "start of the second sheet, 22,523 rows over nine days."
        ),
    ],
    "clickstream": [
        "One row is a click; the step inside a session is click_order.",
        (
            "There is no customer identifier across sessions — only session_id. So the funnel "
            "is counted by sessions, not by people."
        ),
        "The dataset has no purchase flag: the funnel is built by session depth.",
        "Country, category and colour arrive as codes; the key is in the source description.",
        (
            "event_date is assembled from the source's year, month and day: no need for three "
            "numbers in every query."
        ),
    ],
    "online_shoppers": [
        "One row is a session, not a user: the same person may have come several times.",
        "revenue is a purchase in this session; it is the numerator of conversion.",
        "Traffic source, browser and region arrive as codes without a key.",
        "Ten months without January and April: consecutive months cannot be compared.",
    ],
}

PENDING_EN: Final[dict[str, str]] = {
    "postgres": (
        "The tables arrive with the training PostgreSQL: they are read from "
        "information_schema, not described by hand."
    ),
    "s3": (
        "The files arrive with the training data lake: the schema is read from the "
        "parquet footers, not described by hand."
    ),
}


def _english(lines: list[str]) -> list[str]:
    """Последний рубеж: строка с кириллицей английскому читателю не уходит."""
    return [line for line in lines if not _CYRILLIC.search(line)]


def summary_in(summary: DatasetSummary, locale: Locale) -> DatasetSummary:
    """Карточка набора на языке читателя."""
    if locale != Locale.EN:
        return summary
    title, note = CARDS_EN.get(summary.id, (summary.id, ""))
    return summary.model_copy(update={"title": title, "note": note})


def schema_in(schema: DatasetSchema, locale: Locale) -> DatasetSchema:
    """Схема набора на языке читателя: название, пояснение и оговорки."""
    if locale != Locale.EN:
        return schema
    title, note = CARDS_EN.get(schema.id, (schema.id, ""))
    card = DatasetSummary.model_validate(
        schema.model_dump(include=set(DatasetSummary.model_fields))
    )
    pending = datasets.pending_schema(card).caveats
    caveats = (
        [PENDING_EN[schema.kind]]
        if schema.caveats == pending
        else CAVEATS_EN.get(schema.id, _english(schema.caveats))
    )
    return schema.model_copy(update={"title": title, "note": note, "caveats": caveats})
