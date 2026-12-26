"""Инструменты заданий: найти задание по теме и прочитать его условие.

Задания живут в базе одной языковой версией — русской: у `Exercise` нет
перевода. Английскому читателю они поэтому не показываются вовсе — ни
поиском, ни чтением по имени. Ответ тот же, что на пустой поиск и на
несуществующее имя: пересказать русское условие английскому читателю значит
ответить ему на чужом языке, а сказать «есть, но по-русски» — отправить его
в другую версию сайта. Когда у заданий появится английская версия, здесь
появится второй источник, а форма ответа останется прежней.
"""

from typing import Any, ClassVar

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.lab.models import Exercise
from app.features.leo import labels
from app.features.leo.i18n import Phrase
from app.features.leo.tools import Tool, ToolResult
from app.shared.enums import Locale

MAX_EXERCISES = 10

# Языковые версии, у которых задания есть. Условия написаны по-русски.
EXERCISE_LOCALES = frozenset({Locale.RU})

NOTHING_FOUND = Phrase("Заданий по «{asked}» не нашлось.", 'No exercises found for "{asked}".')
NOTHING_FOUND_STEP = Phrase("«{asked}» — ничего не нашлось", '"{asked}" — nothing found')
ANY_SIGN = Phrase("заданным признакам", "the given criteria")
NO_SUCH = Phrase("Задания «{slug}» нет.", 'There is no exercise "{slug}".')
NO_SUCH_STEP = Phrase("«{slug}» — такого задания нет", '"{slug}" — no such exercise')


class FindExercisesTool(Tool):
    """Поиск заданий по теме."""

    name = "find_exercises"
    running_label = Phrase("Ищу задания…", "Looking for exercises…")
    description = Phrase(
        "Найти учебные задания по теме, языку или курсу. Возвращает "
        "идентификаторы и заголовки. Полезно, когда читатель спрашивает, где "
        "потренироваться, и когда рядом с прочитанным материалом есть задание.",
        "Find training exercises by topic, language or course. Returns identifiers "
        "and titles. Useful when the reader asks where to practise, and when there "
        "is an exercise next to the post they read.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "topic": {
                "type": "string",
                "description": Phrase(
                    "Тема: «оконные функции», «группировка»",
                    'Topic: "window functions", "grouping"',
                ),
            },
            "language": {"type": "string", "enum": ["sql", "python", "pyspark"]},
            "course": {"type": "string", "description": Phrase("Слаг курса", "Course slug")},
            "article_slug": {
                "type": "string",
                "description": Phrase(
                    "Задания при этом материале", "Exercises attached to this post"
                ),
            },
        },
        "required": [],
    }

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Отбирает задания по названным признакам."""
        topic = str(arguments.get("topic", "")).strip()
        asked = topic or str(arguments.get("course", "")) or self.say(ANY_SIGN)
        if self.locale not in EXERCISE_LOCALES:
            return self.refuse(NOTHING_FOUND, NOTHING_FOUND_STEP, asked=asked)

        stmt = select(Exercise).where(Exercise.is_public.is_(True))
        if topic:
            # Поиск подстрокой, а не полнотекстовый: заданий десятки, а не
            # тысячи, и заводить под них второй индекс рядом с индексом статей
            # значило бы поддерживать его ради выборки, которая помещается в
            # память целиком.
            like = f"%{topic}%"
            matches: ColumnElement[bool] = or_(
                Exercise.title.ilike(like),
                Exercise.statement.ilike(like),
            )
            stmt = stmt.where(matches)
        for field, column in (
            ("language", Exercise.language),
            ("course", Exercise.course),
            ("article_slug", Exercise.article_slug),
        ):
            value = str(arguments.get(field, "")).strip()
            if value:
                stmt = stmt.where(column == value)

        found = list(
            (await session.scalars(stmt.order_by(Exercise.position).limit(MAX_EXERCISES))).all(),
        )
        if not found:
            return self.refuse(NOTHING_FOUND, NOTHING_FOUND_STEP, asked=asked)

        lines = [
            f"- {item.slug} — {item.title} ({item.language}"
            + (f", курс {item.course}" if item.course else "")
            + (f", набор {item.dataset_id}" if item.dataset_id else "")
            + ")"
            for item in found
        ]
        return ToolResult("\n".join(lines), labels.exercises(len(found), self.locale), [])


class ReadExerciseTool(Tool):
    """Условие задания из базы — не только того, что открыто у читателя."""

    name = "read_exercise"
    running_label = Phrase("Читаю задание…", "Reading the exercise…")
    needs_lookup = True
    description = Phrase(
        "Прочитать условие задания и его требования по идентификатору. "
        "Используй после find_exercises. Для задания, открытого у читателя на "
        "странице, есть get_exercise — он читает то, что человек видит сейчас.",
        "Read an exercise statement and its requirements by identifier. Use it after "
        "find_exercises. For the exercise open on the reader's page there is "
        "get_exercise — it reads what the person sees right now.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "exercise_id": {
                "type": "string",
                "description": Phrase("Идентификатор задания", "Exercise identifier"),
            },
        },
        "required": ["exercise_id"],
    }

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Отдаёт условие; эталон и правила проверки не отдаёт никогда."""
        slug = str(arguments.get("exercise_id", "")).strip()
        if self.locale not in EXERCISE_LOCALES:
            return self.refuse(NO_SUCH, NO_SUCH_STEP, slug=slug)
        found = await session.scalar(
            select(Exercise).where(Exercise.slug == slug, Exercise.is_public.is_(True)),
        )
        if found is None:
            return self.refuse(NO_SUCH, NO_SUCH_STEP, slug=slug)

        listed = "\n".join(f"— {item}" for item in found.requirements)
        body = f"«{found.title}» ({found.language})\n{found.statement}"
        parts = [f"{body}\n\nТребования:\n{listed}" if listed else body]
        if found.dataset_id:
            parts.append(f"Набор данных: {found.dataset_id}.")
        if found.starter_code:
            parts.append(f"Заготовка:\n{found.starter_code}")
        return ToolResult("\n".join(parts), f"«{found.title}»", [])
