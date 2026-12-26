"""Пакет для автора: факты, числа, цитаты и то, чего мы не знаем.

Редактор получает **не ссылку**, а собранный материал. Разница принципиальная:
по ссылке модель пересказывает чужую статью со всеми её оборотами и ошибками,
а по пакету — излагает факты своими словами, и каждый факт привязан к
источнику, по которому его потом проверят.

Собирает пакет дешёвая модель, и это единственное, что она здесь делает:
раскладывает сохранённые тексты на числа, цитаты, даты и пробелы. Оценок она
не выносит, важность не определяет, писать не пробует.

**Отдельным полем — чего не известно.** Это то, чего почти нет у конкурентов и
что отличает добросовестную заметку от пересказа пресс-релиза: «цена для
корпоративных клиентов не объявлена» — такой же результат чтения, как и цена.
"""

from dataclasses import dataclass
from typing import Any, Final

import httpx
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.features.news.event_repository import EventRepository
from app.features.news.llm import ModelRefusedError, Structured
from app.features.news.models import NewsEvent, NewsEvidence
from app.features.news.prompts import fence
from app.features.news.session import release

log = get_logger(__name__)

#: Сколько знаков каждого источника уходит в извлечение. Больше головы статьи
#: не нужно: числа и цитаты живут в начале, а хвост — это «читайте также».
EVIDENCE_CHARS: Final = 6_000

#: Сколько источников показываем модели. Шести хватает: седьмой повторяет
#: первого, а контекст стоит денег.
MAX_EVIDENCE: Final = 6

#: Версия промтов. Лежит рядом с черновиком: статьи месячной давности написаны
#: по другим правилам, и без отметки их качество нельзя ни объяснить, ни
#: сравнить.
PROMPT_VERSION: Final = "2026-10-13.1"

SYSTEM: Final = """\
Ты ассистент редакции. Разложи материалы на проверяемые части.

Правила:
1. Каждый факт, число и цитата обязаны иметь evidence — номер источника, из
   которого взяты. Без источника элемент не включается.
2. Числа переноси ровно как в тексте: значение, единица, к чему относится.
   Не пересчитывай, не округляй, не переводи в другие единицы.
3. Цитата — дословный отрывок в кавычках и имя говорящего. Пересказанная
   своими словами цитата цитатой не является и сюда не идёт.
4. unknown — то, о чём материалы прямо говорят, что это неизвестно или не
   объявлено. Не додумывай, чего в них нет.
5. conflicts — места, где источники расходятся: разные числа, разные даты,
   разные описания одного действия. Указывай обе стороны с их evidence.
6. timeline — только события с названной датой или временем.
7. Ничего не сочиняй. Пустой список лучше выдуманного элемента.

Отвечай только JSON по схеме."""


class Fact(BaseModel):
    """Утверждение с опорой на источник."""

    text: str = Field(max_length=400)
    evidence: list[int] = Field(default_factory=list, max_length=6)


class Number(BaseModel):
    """Число с единицей и предметом — то, что можно сверить точно."""

    value: str = Field(max_length=60)
    unit: str = Field(max_length=60)
    subject: str = Field(max_length=160)
    evidence: list[int] = Field(default_factory=list, max_length=6)


class Quote(BaseModel):
    """Дословный отрывок и тот, кто его произнёс."""

    text: str = Field(max_length=600)
    speaker: str = Field(max_length=160)
    evidence: list[int] = Field(default_factory=list, max_length=6)


class Moment(BaseModel):
    """Точка на линии времени."""

    at: str = Field(max_length=40)
    what: str = Field(max_length=300)
    evidence: list[int] = Field(default_factory=list, max_length=6)


class Conflict(BaseModel):
    """Расхождение источников: обе стороны, а не сведённая версия."""

    about: str = Field(max_length=200)
    sides: list[str] = Field(default_factory=list, max_length=4)
    evidence: list[int] = Field(default_factory=list, max_length=6)


class Extract(BaseModel):
    """Разбор доказательной базы на проверяемые части."""

    facts: list[Fact] = Field(default_factory=list, max_length=20)
    numbers: list[Number] = Field(default_factory=list, max_length=15)
    quotes: list[Quote] = Field(default_factory=list, max_length=8)
    timeline: list[Moment] = Field(default_factory=list, max_length=10)
    unknown: list[str] = Field(default_factory=list, max_length=8)
    conflicts: list[Conflict] = Field(default_factory=list, max_length=6)


@dataclass(frozen=True, slots=True)
class Source:
    """Источник в пакете: то, на что автор ссылается номером."""

    number: int
    evidence_id: str
    org: str
    tier: int
    url: str
    title: str
    text: str


@dataclass(frozen=True, slots=True)
class Package:
    """Всё, из чего пишется статья.

    Ссылку на страницу автор не получает и получить не должен: материал уже
    прочитан и сохранён, а поход по ссылке из текста — это ровно тот путь,
    которым чужая страница диктует модели, что делать.
    """

    event: NewsEvent
    sources: list[Source]
    extract: Extract
    related: list[tuple[str, str]]

    @property
    def empty(self) -> bool:
        """Писать не из чего."""
        return not self.sources or not self.extract.facts

    def evidence_of(self, numbers: list[int]) -> list[str]:
        """Идентификаторы доказательств по их номерам в пакете."""
        by_number = {source.number: source.evidence_id for source in self.sources}
        return [by_number[item] for item in numbers if item in by_number]

    def as_prompt(self) -> dict[str, Any]:
        """Пакет в том виде, в каком его видит автор."""
        return {
            "event": {
                "title": self.event.title,
                "topic": self.event.topic,
                "kind": self.event.kind.value if self.event.kind else None,
                "event_at": self.event.event_at.isoformat() if self.event.event_at else None,
                "independent_orgs": self.event.independent_orgs,
                "has_official": self.event.has_official,
            },
            "sources": [
                {
                    "id": source.number,
                    "org": source.org,
                    "tier": source.tier,
                    "title": source.title,
                }
                for source in self.sources
            ],
            "facts": [item.model_dump() for item in self.extract.facts],
            "numbers": [item.model_dump() for item in self.extract.numbers],
            "quotes": [item.model_dump() for item in self.extract.quotes],
            "timeline": [item.model_dump() for item in self.extract.timeline],
            "unknown": list(self.extract.unknown),
            "conflicts": [item.model_dump() for item in self.extract.conflicts],
            "related": [{"slug": slug, "title": title} for slug, title in self.related],
        }


class Packer:
    """Сборка пакета вокруг события."""

    def __init__(self, session: AsyncSession, client: httpx.AsyncClient | None = None) -> None:
        self._session = session
        self._repo = EventRepository(session)
        self._ask = Structured(client)

    async def build(self, event: NewsEvent) -> Package | None:
        """Собирает пакет или возвращает None, если собирать не из чего."""
        sources = await self._sources(event)
        if not sources:
            log.info("news_package_no_evidence", event_id=str(event.id))
            return None

        # Дальше вопрос к модели, а после него — ещё запрос за связанными
        # событиями. Транзакция, открытая чтением доказательств, до второго
        # запроса не доживёт.
        await release(self._session)

        try:
            extract = await self._ask.ask(
                schema=Extract,
                system=SYSTEM,
                user=_question(sources),
                max_tokens=4096,
            )
        except ModelRefusedError as exc:
            log.warning("news_package_refused", event_id=str(event.id), error=str(exc)[:200])
            return None

        return Package(
            event=event,
            sources=sources,
            extract=extract,
            related=await self._related(event),
        )

    async def _sources(self, event: NewsEvent) -> list[Source]:
        """Доказательства в порядке от первоисточника к пересказу."""
        stmt = (
            select(NewsEvidence)
            .where(NewsEvidence.event_id == event.id)
            .order_by(NewsEvidence.tier.asc(), NewsEvidence.published_at.asc())
            .limit(MAX_EVIDENCE)
        )
        rows = (await self._session.scalars(stmt)).unique().all()
        return [
            Source(
                number=number,
                evidence_id=str(row.id),
                org=row.source.org,
                tier=row.tier,
                url=row.url,
                title=row.title,
                text=row.text[:EVIDENCE_CHARS],
            )
            for number, row in enumerate(rows, 1)
        ]

    async def _related(self, event: NewsEvent) -> list[tuple[str, str]]:
        """Наши прошлые материалы по тем же участникам.

        Контекст, без которого статья будет пересказом: читателю важно не
        только что произошло, но и что этому предшествовало.
        """
        return await self._repo.related_titles(event)


def _question(sources: list[Source]) -> str:
    """Вопрос к модели: сохранённые тексты в ограде и инструкция."""
    blocks = {f"источник-{item.number} ({item.org})": item.text for item in sources}
    return (
        f"{fence(blocks, limit=EVIDENCE_CHARS)}\n\n"
        "Разложи материалы выше на проверяемые части и ответь JSON по схеме. "
        "Номер источника в поле evidence — это число из названия блока."
    )
