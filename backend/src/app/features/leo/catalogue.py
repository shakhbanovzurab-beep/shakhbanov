"""Каталог блога глазами читателя: языковая изоляция данных.

Материал живёт в двух языковых версиях, и это не один текст на двух языках, а
две страницы: у каждой свой адрес, свой заголовок и своя история слагов. Для
читателя русской версии английской страницы не существует. Назвать её нельзя —
заголовок на чужом языке посреди ответа читается как сбой; сослаться нельзя —
адрес английской версии в русской не открывается и отдаёт 404; порекомендовать
нельзя тем более: это совет уйти туда, куда читатель не просил.

Изоляция стоит здесь, на границе агента, а не в каждом инструменте по
отдельности: инструментов, достающих материалы, шесть, и правило, переписанное
шесть раз, разойдётся на седьмом. Всё, что Leo говорит о блоге, проходит через
`visible` или `only_visible`.

Отката на другой язык нет и у витрины: `PostService._version` и
`PostService.cards(posts, locale)` отдают только версию читателя. Отсев здесь
всё равно остаётся — последней проверкой на границе агента. Цена ошибки у
агента выше, чем у ленты: лента, показав чужую карточку, показывает карточку,
а агент утверждает, что материал есть, ведёт к нему ссылкой и цитирует его как
прочитанное. Промах здесь стоит доверия ко всему ответу.
"""

from collections.abc import Iterable
from typing import Protocol

from app.core.logging import get_logger
from app.features.posts.models import Post, PostTranslation
from app.features.posts.schemas import PostCard
from app.shared.enums import Locale

log = get_logger(__name__)

# Раздел, которого у материала нет, — на языке читателя: строка идёт в ответ.
NO_CATEGORY: dict[Locale, str] = {Locale.RU: "без раздела", Locale.EN: "no section"}


class HasCard(Protocol):
    """Что угодно с карточкой материала: попадание поиска, рекомендация."""

    @property
    def post(self) -> PostCard: ...


def visible(post: Post, locale: Locale) -> PostTranslation | None:
    """Языковая версия материала для этого читателя.

    `None` означает не «нет перевода», а «для этого читателя такого материала
    нет»: отвечать на это надо так же, как на несуществующий слаг.
    """
    return post.translation(locale)


def only_visible[ItemT: HasCard](items: Iterable[ItemT], locale: Locale) -> list[ItemT]:
    """Оставляет из выдачи только материалы на языке читателя.

    Ветви поиска и так фильтруют по языку, а рекомендатель — нет; но дело не
    только в нём. Отсев здесь — последняя проверка перед тем, как выдача станет
    словами ответа, и он не зависит от того, кто и с какими условиями собирал
    кандидатов. Отброшенное считается и попадает в лог: молчаливый отсев
    превратил бы расхождение выдачи с каталогом в норму.
    """
    everything = list(items)
    kept = [item for item in everything if item.post.locale == locale]
    dropped = len(everything) - len(kept)
    if dropped:
        log.info("leo_locale_isolated", locale=locale.value, dropped=dropped)
    return kept


def category_name(post: Post, locale: Locale) -> str:
    """Название раздела на языке читателя."""
    if post.category is None:
        return NO_CATEGORY[locale]
    return post.category.name_en if locale == Locale.EN else post.category.name_ru


def cite(translation: PostTranslation, meta: str) -> dict[str, str]:
    """Источник под ответом.

    Адрес берётся у языковой версии, а не у материала: `posts.slug` — это
    опознаватель в базе, а ссылку читателю рисует фронтенд, подставляя слаг в
    маршрут своей версии. Русский опознаватель в английском маршруте даёт 404.
    """
    return {"slug": translation.slug, "title": translation.title, "meta": meta}
