"""Побочные эффекты публикации материала.

Опубликовать статью — это не только записать строку в `posts`. Тот же факт
обязаны узнать поисковики (через сверку Гонца), семантический индекс, кэш
фронтенда и читатели (колокольчик и push о новой статье), иначе материал
существует, а найти его нельзя: в ленте он появится через минуты, в поиске
по сайту — только после ночного прохода, в выдаче Яндекса и Bing — когда
краулер сам решит заглянуть.

Ни один из этих вызовов не вправе уронить публикацию: недоступный Redis или
погашенный фронтенд — не причина отказать редактору в сохранении статьи.
Поэтому каждый шаг изолирован и в худшем случае оставляет запись в логе.
"""

from app.core.logging import get_logger
from app.features.notifications.jobs import broadcast_new_post
from app.features.notifications.service.broadcast import is_announceable
from app.features.posts.models import Post
from app.features.search.jobs import reindex_post
from app.features.seo.indexnow.jobs import request_sync
from app.shared.enums import Locale
from app.shared.paths import article_path, locale_prefix, post_section
from app.shared.revalidate import revalidate_frontend

log = get_logger(__name__)

# Теги кэша Next.js. Совпадают с тем, чем помечает запросы `apiFetch`:
# «posts» накрывает все списки, «post:<slug>» — одну страницу статьи,
# «taxonomy» — счётчики разделов, тегов и серий.
_LIST_TAGS = ("posts", "taxonomy")


def _category_slug(post: Post) -> str | None:
    return post.category.slug if post.category is not None else None


def article_paths(post: Post) -> list[str]:
    """Адреса самой статьи — по одному на языковую версию.

    Адрес принадлежит языковой версии, поэтому английская страница живёт по
    своему слагу под префиксом языка. Один общий адрес сбрасывал бы кэш
    несуществующей страницы и оставлял бы настоящую английскую нетронутой.
    """
    # Опознаватель материала — адрес только русской версии: у материала,
    # написанного лишь по-английски, `/blog/<опознаватель>` отвечает 404.
    category = _category_slug(post)
    paths = [article_path(Locale.RU, post.slug, category)] if post.translation(Locale.RU) else []
    for translation in post.translations:
        path = article_path(translation.locale, translation.slug, category)
        if path not in paths:
            paths.append(path)
    return paths


def affected_paths(post: Post) -> list[str]:
    """Адреса, которые публикация материала делает устаревшими.

    По нему сбрасывается кэш фронтенда. Помимо самой статьи меняются главная
    и лента, страницы её раздела, серии и каждого тега — карточка материала
    стоит на всех. В IndexNow этот список не уходит: в нём есть указатели
    ниже порога индексации, а поисковикам сообщается только карта сайта.
    """
    paths = article_paths(post)
    # Указатели — в каждой языковой версии, где материал есть: карточка
    # английской версии стоит на английских страницах, и только на них.
    for locale in sorted({tr.locale for tr in post.translations}):
        prefix = locale_prefix(locale)
        # Лента раздела: новости — архив `/news` (D-09), остальное — `/blog`.
        paths.extend((prefix or "/", f"{prefix}/{post_section(_category_slug(post))}"))
        if post.category is not None:
            paths.append(f"{prefix}/category/{post.category.slug}")
        if post.series is not None:
            paths.append(f"{prefix}/series/{post.series.slug}")
        paths.extend(f"{prefix}/tag/{tag.slug}" for tag in post.tags)
    return paths


def cache_tags(post: Post) -> list[str]:
    """Теги кэша страницы статьи — по слагу каждой языковой версии.

    `apiFetch` помечает запрос тем слагом, что стоит в адресе. У английской
    версии он свой, и тег материала её страницу не накрывает.
    """
    slugs = {post.slug, *(translation.slug for translation in post.translations)}
    return [*_LIST_TAGS, *(f"post:{slug}" for slug in sorted(slugs))]


async def _revalidate_frontend(post: Post) -> None:
    """Сбрасывает кэш Next.js по тегам и адресам этого материала."""
    await revalidate_frontend(
        cache_tags(post),
        affected_paths(post),
        reason=f"post:{post.slug}",
    )


async def _reindex(post: Post) -> None:
    """Ставит материал в очередь на переиндексацию.

    Задача не выполняется здесь же: эмбеддинги статьи стоят секунд, а
    редактор ждёт ответа формы. Пропущенную задачу подберёт ночной проход.
    """
    try:
        await reindex_post.kiq(str(post.id))
    except Exception as exc:  # noqa: BLE001 — брокер не должен ронять публикацию
        log.warning("reindex_enqueue_failed", slug=post.slug, error=type(exc).__name__)


async def announce(post: Post) -> None:
    """Рассылает факт публикации всем, кто обязан о нём знать.

    Кэш и индекс обновляются при любом статусе: снятая статья обязана пропасть
    из ленты и из поиска по сайту так же быстро, как появилась.

    Поисковикам публикация сама ничего не шлёт — она ставит сверку Гонца
    (`seo.indexnow`). Тот сравнит карту сайта с журналом и сообщит ровно о
    том, что изменилось: о новой или правленой странице, а о снятой — только
    после того, как база и ответ сайта подтвердили её уход (T-51). Список
    адресов отсюда для этого не годится: в нём есть указатели ниже порога
    индексации и языковые архивы без материалов.
    """
    await _revalidate_frontend(post)
    await _reindex(post)
    await request_sync(f"post:{post.slug}")
    await _tell_readers(post)


async def _tell_readers(post: Post) -> None:
    """Ставит рассылку о новой статье — колокольчик и push.

    Звонит только свежая статья (см. `is_announceable`): правка старой и
    проход `publish.sh --all` не будят никого. Повтор для той же статьи
    безопасен — рассылка идемпотентна по ключу события.
    """
    if not is_announceable(post):
        return
    try:
        await broadcast_new_post.kiq(str(post.id))
    except Exception as exc:  # noqa: BLE001 — брокер не должен ронять публикацию
        # Рассылка — один `INSERT … SELECT`, и без брокера она дешевле
        # потерянного звонка: выполняется здесь же.
        log.warning("broadcast_enqueue_failed", slug=post.slug, error=type(exc).__name__)
        try:
            await broadcast_new_post(str(post.id))
        except Exception as inline:  # noqa: BLE001 — и она не должна ронять публикацию
            log.warning("broadcast_failed", slug=post.slug, error=type(inline).__name__)
