"""Снимок страницы на языке читателя.

Снимок собирает браузер, и всё, что в нём написано, — слова страницы, а не
каталога. Заголовок статьи приезжает таким, каким его нарисовала страница,
слаг — тем, что стоит в адресе, а условие задания — тем, что лежит во
фронтенде. Агенту этого мало: заголовок и слаг он повторит читателю и
поставит в ссылку, и верить им на слово нельзя. Поэтому здесь, до того как
снимок попадёт в состояние графа:

- статья берётся из каталога по слагу и через `visible`: заголовок и слаг —
  той версии, которую читает этот читатель; материала без неё на странице
  для агента нет;
- текст задания, у которого нет версии на языке читателя, не пересказывается.
  Задания пока написаны только по-русски, и на английской странице агент
  знает, что задание есть, но его русское условие английскому читателю не
  цитирует.

Сверка маршрута с языком обращения живёт в роутере: страница чужой версии —
это отказ, а не повод тихо переписать снимок.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.lab.schemas import LabExerciseBrief
from app.features.leo.catalogue import visible
from app.features.leo.i18n import Phrase
from app.features.leo.language import fits_line
from app.features.leo.page import LabBlockSnapshot, PageContext
from app.features.posts.repository import PostRepository
from app.shared.enums import Locale

NO_STATEMENT = Phrase(
    "У этого задания нет условия на русском языке.",
    "This exercise has no English version of its statement yet.",
)


def _readable(text: str, locale: Locale) -> bool:
    """Можно ли показать строку читателю этой версии."""
    return not text or fits_line(text, locale)


def _brief(brief: LabExerciseBrief, block_id: str, locale: Locale) -> LabExerciseBrief:
    """Условие задания — если оно написано на языке читателя."""
    texts = [brief.title, brief.statement, *brief.requirements]
    if all(_readable(text, locale) for text in texts):
        return brief
    return LabExerciseBrief(id=brief.id, title=block_id, statement=NO_STATEMENT(locale))


def block_in(block: LabBlockSnapshot, locale: Locale) -> LabBlockSnapshot:
    """Блок без текста чужой языковой версии: заголовка и условия задания.

    Код, ячейки и вывод — работа самого читателя и результат его запуска; они
    остаются как есть: агент правит то, что лежит в блоке, а не перевод.

    Русская страница не сверяется: задания и заголовки блоков написаны
    по-русски, а латиница в них законна — `SELECT title FROM film` в
    требовании задания по доле букв неотличим от английского текста.
    """
    if locale == Locale.RU:
        return block
    update: dict[str, object] = {}
    if not _readable(block.title, locale):
        update["title"] = ""
    if block.exercise is not None:
        brief = _brief(block.exercise, block.id, locale)
        if brief is not block.exercise:
            update["exercise"] = brief
    return block.model_copy(update=update) if update else block


async def page_in(
    session: AsyncSession,
    page: PageContext | None,
    locale: Locale,
) -> PageContext | None:
    """Снимок страницы, приведённый к версии читателя."""
    if page is None:
        return None
    title: str | None = None
    slug: str | None = None
    if page.article_slug:
        post = await PostRepository(session).get_by_slug(page.article_slug, locale=locale)
        translation = visible(post, locale) if post is not None else None
        if translation is not None:
            title, slug = translation.title, translation.slug
    return page.model_copy(
        update={
            "article_title": title,
            "article_slug": slug,
            "blocks": [block_in(block, locale) for block in page.blocks],
        },
    )
