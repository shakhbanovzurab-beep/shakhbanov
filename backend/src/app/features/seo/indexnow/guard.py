"""Кто и о чём вправе сообщать поисковикам (T-50).

Отправка разрешена только при всех условиях сразу: индексация включена,
ключ задан и годится по протоколу, `SITE_URL` — боевой хост по https без
порта и пути. Каждое условие проверяется здесь и только здесь: и отправка, и
файл ключа, и постановка задачи спрашивают одну функцию.
"""

import re
from typing import Final
from urllib.parse import urlsplit

from app.core.config import settings

# Ключ по протоколу IndexNow: от 8 до 128 знаков из латиницы, цифр и дефиса.
KEY_PATTERN: Final = re.compile(r"[A-Za-z0-9-]{8,128}")


def indexnow_key() -> str | None:
    """Ключ из собственной настройки, если он задан и годится по протоколу.

    Раньше ключ выводился хешем из `SECRET_KEY`, и ротация секрета молча
    меняла адрес ключевого файла. Теперь это независимое значение; `None`
    значит, что IndexNow на этом стенде не настроен или настроен неверно, —
    чем именно, говорит `refusal()`.
    """
    secret = settings.indexnow_key
    if secret is None:
        return None
    value = secret.get_secret_value().strip()
    return value if KEY_PATTERN.fullmatch(value) else None


def origin() -> str:
    """Адрес сайта без завершающего слэша."""
    return settings.site_url.rstrip("/")


def _is_production_host() -> bool:
    """`SITE_URL` — ровно `https://<INDEXNOW_HOST>`: без порта, пути и параметров."""
    parts = urlsplit(settings.site_url)
    return (
        parts.scheme == "https"
        and parts.hostname == settings.indexnow_host
        and parts.port is None
        and parts.path in {"", "/"}
        and not parts.query
        and not parts.fragment
    )


def refusal() -> str | None:
    """Почему отправлять нельзя, или `None`, если можно."""
    if not settings.indexing_allowed:
        return "индексация выключена (ALLOW_INDEXING=false)"
    secret = settings.indexnow_key
    if secret is None or not secret.get_secret_value().strip():
        return "ключ не задан (INDEXNOW_KEY)"
    if indexnow_key() is None:
        return "ключ не по протоколу: 8–128 знаков из латиницы, цифр и дефиса"
    if not _is_production_host():
        return f"SITE_URL не боевой хост https://{settings.indexnow_host}"
    return None


def owns(url: str) -> bool:
    """Адрес принадлежит этому хосту и не несёт параметров.

    Протокол отвергает пачку целиком, если в ней есть чужой адрес, а адрес с
    параметрами — по определению не канонический (T-15).
    """
    if "?" in url or "#" in url:
        return False
    base = origin()
    return url == base or url.startswith(f"{base}/")


def path_of(url: str) -> str:
    """Путь адреса этого хоста: `https://shakhbanov.org/en/blog/x` → `/en/blog/x`."""
    return url[len(origin()) :] or "/"
