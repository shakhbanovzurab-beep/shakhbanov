"""Разрешение адресов, переехавших со старой платформы."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.seo.models import Redirect

# Длина пути, за которой правило заведомо не найдётся: столбец `old_path`
# объявлен `String(512)`, и адрес длиннее просто не мог быть в него записан.
MAX_PATH = 512


@dataclass(frozen=True, slots=True)
class Rule:
    """Найденное правило переезда в том виде, в каком его применяет прокси."""

    old_path: str
    new_path: str | None
    status: int


def normalize_path(raw: str) -> str:
    """Приводит путь к той форме, в которой правила хранятся.

    Старые адреса проиндексированы со слэшем на конце
    (`/about-me/`), а новая платформа живёт без него. Если бы правило искалось
    по точному совпадению, `/about-me/` сначала получил бы 308 на форму без
    слэша и только потом 301 на новый адрес — цепочка из двух переходов,
    запрещённая стандартом самого проекта. Поэтому обе формы приводятся к
    одной ещё до поиска, и переход остаётся один.

    Строка запроса отбрасывается: `?utm_source=...` не делает адрес другим
    документом, а правило на каждую метку кампании не напишешь.
    """
    path = raw.split("?", 1)[0].split("#", 1)[0]
    if not path.startswith("/"):
        path = f"/{path}"
    while len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return path


async def resolve(session: AsyncSession, raw_path: str) -> Rule | None:
    """Правило для входящего адреса или `None`, если переезда по нему нет."""
    path = normalize_path(raw_path)
    if len(path) > MAX_PATH:
        return None
    found = await session.scalar(select(Redirect).where(Redirect.old_path == path))
    if found is None:
        return None
    return Rule(found.old_path, found.new_path, found.status)


async def all_rules(session: AsyncSession) -> list[Rule]:
    """Вся карта переезда целиком.

    Прокси держит её в памяти и обновляет по времени, а не ходит в базу на
    каждый запрос: правил сотни, меняются они в день переключения, и запрос к
    API на каждой странице сайта был бы платой за то, что помещается в словарь.
    """
    rows = await session.scalars(select(Redirect).order_by(Redirect.old_path))
    return [Rule(row.old_path, row.new_path, row.status) for row in rows]
