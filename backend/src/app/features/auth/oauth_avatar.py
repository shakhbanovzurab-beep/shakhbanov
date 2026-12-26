"""Фото профиля Яндекса или VK ID — аватаром на сайте.

Ссылка приходит в профиле провайдера, но показывать её как есть нельзя:
чужая картинка на чужом домене не пройдёт ни политику содержимого страницы,
ни проверку, которой подвергается любой аватар, загруженный руками. Поэтому
фото скачивается сервером и кладётся тем же путём, что ручной аватар
(`MediaService.upload_avatar`): тип, сигнатура формата, размер, гардрейл
содержимого, своё хранилище.

Скачивание — чужой адрес из чужого ответа, поэтому ходить можно только к
доменам самих провайдеров и только по HTTPS, и переход по редиректу
проверяется так же, как первый адрес. Аватар, который читатель уже поставил
сам, не заменяется: фото провайдера — подсказка для пустого профиля, а не
источник правды.

Всё это идёт фоновой задачей (`jobs.adopt_avatar`): проверка содержимого —
секунды, и вход не должен их ждать.
"""

from typing import Final
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.core.logging import get_logger
from app.features.media.service import AVATAR_CONTENT_TYPES, AVATAR_MAX_BYTES, MediaService
from app.features.users.models import User

log = get_logger(__name__)

# Домены, откуда провайдеры отдают фото профиля. Точное имя — сам хост,
# с точкой в начале — любой его поддомен (у VK это `sun9-80.userapi.com`).
_HOSTS: Final = (
    "avatars.yandex.net",
    ".userapi.com",
    ".vk.com",
    ".vk.ru",
    ".vkuserphoto.ru",
    ".mycdn.me",
    "lh3.googleusercontent.com",
    "avatars.githubusercontent.com",
)
_TIMEOUT: Final = httpx.Timeout(8.0, connect=3.0)
_MAX_REDIRECTS: Final = 3


def trusted(url: str) -> bool:
    """Можно ли идти по адресу: HTTPS и домен самого провайдера."""
    parsed = httpx.URL(url)
    host = parsed.host.lower()
    if parsed.scheme != "https" or not host:
        return False
    return any(host == item or (item.startswith(".") and host.endswith(item)) for item in _HOSTS)


async def fetch_avatar(url: str) -> tuple[bytes, str] | None:
    """Скачивает фото: не больше предела аватара и только с доверенных доменов."""
    async with httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=False) as client:
        for _ in range(_MAX_REDIRECTS + 1):
            if not trusted(url):
                log.warning("oauth_avatar_untrusted", host=httpx.URL(url).host)
                return None
            async with client.stream("GET", url) as response:
                if response.is_redirect:
                    url = str(response.url.join(response.headers.get("location", "")))
                    continue
                if response.status_code != httpx.codes.OK:
                    return None
                content_type = response.headers.get("content-type", "").split(";")[0].strip()
                if content_type not in AVATAR_CONTENT_TYPES:
                    return None
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > AVATAR_MAX_BYTES:
                        return None
                return bytes(body), content_type
    return None


async def adopt_avatar(session: AsyncSession, user_id: UUID, url: str) -> bool:
    """Ставит фото провайдера аватаром, если своего у читателя нет."""
    user = await session.get(User, user_id)
    if user is None or user.avatar_url:
        return False
    try:
        fetched = await fetch_avatar(url)
    except httpx.HTTPError as failure:
        log.warning("oauth_avatar_unavailable", error=type(failure).__name__)
        return False
    if fetched is None:
        return False
    try:
        stored = await MediaService().upload_avatar(*fetched)
    except DomainError as refused:
        log.info("oauth_avatar_rejected", code=refused.code)
        return False
    # Пока картинка проверялась, читатель мог поставить аватар сам.
    if await session.scalar(select(User.avatar_url).where(User.id == user_id)):
        return False
    user.avatar_url = stored
    await session.commit()
    log.info("oauth_avatar_adopted", user_id=str(user_id))
    return True
