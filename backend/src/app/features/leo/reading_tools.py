"""Инструменты пути чтения: серия по порядку и что почитать дальше.

Оба отвечают не на вопрос «что написано», а на вопрос «куда идти», и оба
обязаны вести только по страницам языковой версии читателя: путь, который
посередине уводит на другой язык, обрывается ровно там.
"""

from typing import Any, ClassVar, Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo import labels
from app.features.leo.catalogue import cite, only_visible, visible
from app.features.leo.i18n import Phrase
from app.features.leo.tools import Tool, ToolResult
from app.features.recsys.schemas import RecReason
from app.features.recsys.service import RecommendationService
from app.features.taxonomy.models import Series
from app.shared.enums import Locale, RecSurface

# Во сколько раз больше кандидатов просить у рекомендателя: часть выдачи
# заберёт отсев чужой языковой версии.
RECOMMEND_POOL = 3
MAX_RECOMMENDATIONS = 6

# Почему материал попал в выдачу. Рекомендатель отдаёт код, фразу подбирает
# тот, кто её показывает: строка рекомендателя на одном языке уезжала бы в
# другую версию как есть.
REASONS: Final[dict[str, Phrase]] = {
    RecReason.SIMILAR_TO_READ: Phrase("похоже на прочитанное", "similar to what you read"),
    RecReason.YOUR_SECTION: Phrase("из вашего раздела", "from a section you read"),
    RecReason.FRESH: Phrase("свежее", "new"),
    RecReason.POPULAR: Phrase("популярное", "popular"),
    RecReason.SIMILAR: Phrase("близко по теме", "close in topic"),
}
# Причина, которой нет в словаре, читателю не показывается: незнакомый код
# мог прийти строкой на чужом языке.
DEFAULT_REASON = Phrase("подходит по теме", "fits the topic")

NO_SUCH_SERIES = Phrase("Серия «{slug}» не найдена.", 'Series "{slug}" was not found.')
NO_SUCH_SERIES_STEP = Phrase("«{slug}» — такой серии нет", '"{slug}" — no such series')


def reason_text(code: object, locale: Locale) -> str:
    """Причина рекомендации словами читателя."""
    phrase = REASONS.get(str(code)) if code is not None else None
    return (phrase or DEFAULT_REASON)(locale)


class ListSeriesTool(Tool):
    """Список материалов серии в порядке чтения."""

    name = "list_series"
    running_label = Phrase("Смотрю состав серии…", "Looking at the series…")
    needs_lookup = True
    description = Phrase(
        "Показать материалы серии по порядку. Полезно, когда читатель спрашивает, "
        "с чего начать изучение темы.",
        "List the posts of a series in reading order. Useful when the reader asks "
        "where to start with a topic.",
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "series_slug": {"type": "string", "description": Phrase("Слаг серии", "Series slug")},
        },
        "required": ["series_slug"],
    }

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Отдаёт упорядоченный список материалов серии."""
        slug = str(arguments.get("series_slug", "")).strip()
        series = await session.scalar(select(Series).where(Series.slug == slug))
        if series is None:
            return self.refuse(NO_SUCH_SERIES, NO_SUCH_SERIES_STEP, slug=slug)

        posts = sorted(
            (p for p in series.posts if p.is_public),
            key=lambda p: p.series_position or 0,
        )
        title_series = series.title_en if self.locale == Locale.EN else series.title_ru
        # Материал серии без версии на языке читателя пропускается целиком, а
        # не показывается чужим заголовком: серия — это порядок чтения, и
        # ставить в него страницу, которую читателю не прочесть, значит
        # оборвать ему путь ровно посередине.
        lines, citations = [], []
        for post in posts:
            translation = visible(post, self.locale)
            if translation is None:
                continue
            place = post.series_position or "—"
            lines.append(f"{place}. {translation.title} (slug={translation.slug})")
            citations.append(cite(translation, title_series))
        if not lines:
            # Серия, в которой у читателя нет ни одного материала, для него не
            # существует. Отказ тот же, что у несуществующей серии: «на этом
            # языке пусто» сообщало бы, что на другом — нет.
            return self.refuse(NO_SUCH_SERIES, NO_SUCH_SERIES_STEP, slug=slug)
        heading = Phrase("Серия «{title}»:", 'Series "{title}":')
        summary = Phrase("«{title}» — {found}", '"{title}" — {found}')
        return ToolResult(
            self.say(heading, title=title_series) + "\n" + "\n".join(lines),
            self.say(summary, title=title_series, found=labels.posts(len(lines), self.locale)),
            citations,
        )


class RecommendTool(Tool):
    """Персональная рекомендация следующего материала."""

    name = "recommend_next"
    running_label = Phrase("Подбираю, что почитать…", "Picking what to read next…")
    description = Phrase(
        "Подобрать, что читателю почитать дальше, с учётом его истории чтения. "
        "Используй, когда спрашивают «что дальше» или «с чего начать».",
        "Pick what the reader should read next, based on their reading history. "
        'Use it when they ask "what next" or "where do I start".',
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": MAX_RECOMMENDATIONS}},
        "required": [],
    }

    def __init__(self, locale: Locale, user_id: UUID | None) -> None:
        super().__init__(locale)
        self._user_id = user_id

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Обращается к рекомендателю и пересказывает выдачу словами."""
        limit = min(int(arguments.get("limit", 3)), MAX_RECOMMENDATIONS)
        response = await RecommendationService(session).recommend(
            RecSurface.ARTICLE_FOOTER,
            self.locale,
            user_id=self._user_id,
            # Кандидатов просится с запасом: отсев чужой языковой версии режет
            # выдачу уже после рекомендателя, и без запаса читатель получал бы
            # одну рекомендацию там, где просил три.
            limit=limit * RECOMMEND_POOL,
        )
        items = only_visible(response.items, self.locale)[:limit]
        if not items:
            return self.refuse(
                Phrase("Пока нечего порекомендовать.", "Nothing to recommend yet."),
                Phrase("пока нечего предложить", "nothing to suggest yet"),
            )

        lines = [
            f"- {item.post.title} ({reason_text(item.reason, self.locale)}, slug={item.post.slug})"
            for item in items
        ]
        citations = [
            {
                "slug": item.post.slug,
                "title": item.post.title,
                "meta": item.post.category.name if item.post.category else "",
            }
            for item in items
        ]
        return ToolResult("\n".join(lines), labels.posts(len(lines), self.locale), citations)
