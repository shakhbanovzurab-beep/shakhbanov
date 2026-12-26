"""Инструменты данных учебной среды: каталог наборов и схема набора.

Они лежат в базе, поэтому это обычные серверные инструменты — в отличие от
страничных, которые читают снимок, и клиентских, которые исполняет браузер.

Карточки и оговорки наборов — редакторский текст, и у английского читателя
он свой (`lab/datasets_en.py`): пересказывать английскому читателю русскую
оговорку значило бы отвечать ему на чужом языке."""

from typing import Any, ClassVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.lab import datasets
from app.features.lab.datasets_en import schema_in, summary_in
from app.features.lab.service import LabService
from app.features.leo import labels
from app.features.leo.i18n import Phrase
from app.features.leo.tools import Tool, ToolResult
from app.shared.enums import Locale


class ListDatasetsTool(Tool):
    """Каталог учебных наборов данных."""

    name = "list_datasets"
    running_label = Phrase("Смотрю наборы данных…", "Looking at the datasets…")
    description = Phrase(
        "Перечислить учебные наборы данных: идентификатор, движок и о чём набор. "
        "Можно сузить до конкретного курса.",
        "List the training datasets: identifier, engine and what each one is about. "
        "Can be narrowed to one course.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "course": {"type": "string", "description": Phrase("Слаг курса", "Course slug")},
        },
        "required": [],
    }

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Отдаёт карточки наборов."""
        del session
        course = str(arguments.get("course", "")).strip() or None
        found = [summary_in(item, self.locale) for item in datasets.summaries(course)]
        none = Phrase("наборов нет", "no datasets")
        if not found and course:
            return self.refuse(
                Phrase(
                    "Наборов данных для курса «{course}» нет.", 'No datasets for course "{course}".'
                ),
                none,
                course=course,
            )
        if not found:
            return self.refuse(Phrase("Наборов данных нет.", "There are no datasets."), none)
        lines = [f"- {item.id} — {item.title} ({item.engine}). {item.note}" for item in found]
        return ToolResult("\n".join(lines), labels.datasets(len(found), self.locale), [])


TABLE = Phrase(
    "Таблица {name} (~{rows} строк): {columns}", "Table {name} (~{rows} rows): {columns}"
)
RELATION = Phrase("Связь: {source} → {target} по {on}", "Relation: {source} → {target} on {on}")
STORED = Phrase("Файл {path} ({format}, {size} б)", "File {path} ({format}, {size} B)")
CAVEAT = Phrase("Оговорка: {text}", "Caveat: {text}")


class DatasetSchemaTool(Tool):
    """Схема учебного набора: таблицы, колонки, связи.

    Читается у того, кто набором владеет, а не описывается по памяти. Имена
    колонок агент обязан брать отсюда: выдуманные ломают запрос молча.
    """

    name = "get_dataset_schema"
    running_label = Phrase("Читаю схему данных…", "Reading the data schema…")
    description = Phrase(
        "Прочитать схему учебного набора: таблицы, колонки с типами, связи между "
        "таблицами и примеры строк. Вызывай до того, как писать SQL или читать данные.",
        "Read the schema of a training dataset: tables, typed columns, relations between "
        "tables and sample rows. Call it before writing SQL or reading the data.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "dataset_id": {
                "type": "string",
                "description": Phrase("Идентификатор набора", "Dataset identifier"),
            },
        },
        "required": ["dataset_id"],
    }

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Отдаёт состав набора словами."""
        del session
        dataset_id = str(arguments.get("dataset_id", "")).strip()
        if not dataset_id:
            return self.refuse(
                Phrase("Не назван набор данных.", "No dataset was named."),
                Phrase("набор не назван", "no dataset named"),
            )

        try:
            schema = schema_in(await LabService().dataset_schema(dataset_id), self.locale)
        except Exception:  # noqa: BLE001 — недоступность набора не рвёт диалог
            return self.refuse(
                Phrase(
                    "Схему набора «{dataset}» сейчас не прочитать.",
                    'The schema of dataset "{dataset}" cannot be read right now.',
                ),
                Phrase("«{dataset}» — схема недоступна", '"{dataset}" — schema unavailable'),
                dataset=dataset_id,
            )

        heading = Phrase(
            "Набор «{title}» ({engine}). {note}", 'Dataset "{title}" ({engine}). {note}'
        )
        parts = [self.say(heading, title=schema.title, engine=schema.engine, note=schema.note)]
        for table in schema.tables:
            columns = ", ".join(
                f"{column.name} {column.type}"
                + (" PK" if column.primary_key else "")
                + (f" → {column.references}" if column.references else "")
                for column in table.columns
            )
            parts.append(self.say(TABLE, name=table.name, rows=table.approx_rows, columns=columns))
        parts.extend(
            self.say(RELATION, source=relation.from_table, target=relation.to, on=relation.on)
            for relation in schema.relations
        )
        parts.extend(
            self.say(STORED, path=item.path, format=item.format, size=item.size_bytes)
            for item in schema.objects
        )
        parts.extend(self.say(CAVEAT, text=item) for item in schema.caveats)

        summary = Phrase("«{title}» — {count}", '"{title}" — {count}')
        return ToolResult(
            "\n".join(parts),
            self.say(
                summary, title=schema.title, count=labels.tables(len(schema.tables), self.locale)
            ),
            [],
        )


def build_data_tools(locale: Locale) -> dict[str, Tool]:
    """Инструменты знаний о данных."""
    tools: list[Tool] = [ListDatasetsTool(locale), DatasetSchemaTool(locale)]
    return {tool.name: tool for tool in tools}
