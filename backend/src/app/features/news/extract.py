"""Чтение чужой страницы: заголовок, дата и текст.

Отдельный модуль, потому что это единственное место, где мы имеем дело с
разметкой чужого сайта. Разбор идёт готовой библиотекой, а не своими
правилами: отделить статью от меню, подвала и блоков «читайте также» —
задача, на которой самодельные решения ломаются молча и незаметно, отдавая в
конвейер текст навигации вместо новости.

**Всё, что отсюда выходит, — недоверенные данные.** Дальше этот текст уедет в
промт, поэтому длина ограничена здесь, у входа, а не там, где о ней забудут.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Final

import anyio.to_thread
import trafilatura

from app.core.logging import get_logger
from app.shared.content import excerpt

log = get_logger(__name__)

#: Потолок на текст статьи. Новость длиннее — редкость; всё, что сверху,
#: почти наверняка не статья, а слипшаяся лента материалов.
MAX_BODY: Final = 40_000

#: Длина лида: он участвует в сравнении и в кластеризации, а не в чтении.
LEAD_CHARS: Final = 600

#: Короче этого извлечение считается неудавшимся: страница-приложение отдаёт
#: пустой каркас, и принять его за статью значило бы отдать в конвейер ничто.
MIN_BODY: Final = 200


@dataclass(frozen=True, slots=True)
class Article:
    """Что удалось прочитать со страницы."""

    title: str | None
    lead: str | None
    body: str
    published_at: datetime | None
    author: str | None

    @property
    def empty(self) -> bool:
        """Страница не дала текста, за который стоит браться."""
        return len(self.body) < MIN_BODY


def _moment(raw: str | None) -> datetime | None:
    """Дата публикации из разметки страницы.

    Нужна там, где ленте верить нельзя. Карта сайта отдаёт время последней
    правки, а не публикации: у Anthropic анонс трёхлетней давности приезжает
    с сегодняшней датой, и без этой проверки он вышел бы новостью дня.
    """
    if not raw:
        return None
    try:
        parsed = date.fromisoformat(raw[:10])
    except ValueError:
        return None
    return datetime(parsed.year, parsed.month, parsed.day, tzinfo=UTC)


def read(html: str) -> Article:
    """Разбирает страницу. Синхронно — вызов идёт из потока, см. `read_async`."""
    meta = trafilatura.extract_metadata(html)
    body = (
        trafilatura.extract(
            html,
            include_comments=False,
            include_tables=False,
            # Точность важнее полноты: лишний абзац навигации в доказательной
            # базе хуже, чем потерянный абзац статьи.
            favor_precision=True,
        )
        or ""
    )[:MAX_BODY]

    title = meta.title if meta else None
    return Article(
        title=title.strip() if title else None,
        lead=excerpt(body, LEAD_CHARS) if body else None,
        body=body,
        published_at=_moment(meta.date if meta else None),
        author=(meta.author or None) if meta else None,
    )


async def read_async(html: str) -> Article:
    """Разбор в отдельном потоке: он упирается в процессор, а не в сеть."""
    return await anyio.to_thread.run_sync(read, html)
