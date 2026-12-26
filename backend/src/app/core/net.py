"""Разбор сетевых данных запроса за обратным прокси."""

from collections.abc import Mapping
from ipaddress import ip_address
from typing import Final

from fastapi import Request

from app.core.config import settings

FORWARDED_FOR_HEADER: Final = "x-forwarded-for"
# Максимальная длина текстового адреса: IPv6 с зоной укладывается в 45 знаков.
MAX_IP_LENGTH: Final = 45


def _valid(value: str) -> str | None:
    """Возвращает адрес, если он разбирается как IP, иначе None."""
    candidate = value.strip()
    if not candidate or len(candidate) > MAX_IP_LENGTH:
        return None
    try:
        ip_address(candidate)
    except ValueError:
        return None
    return candidate


def resolve_client_ip(headers: Mapping[str, str], peer: str | None) -> str | None:
    """Клиентский адрес с учётом доверенных прокси.

    Читать крайний левый элемент `X-Forwarded-For` нельзя: прокси **дописывает**
    к заголовку, а не переписывает его, поэтому слева лежит ровно то, что
    прислал клиент. Раньше значение бралось именно оттуда — и адрес, попадавший
    в запись о согласии по 152-ФЗ, в журнал сессий и в проверку Turnstile,
    подделывался одним заголовком.

    Считаем справа: последний элемент дописал ближайший прокси, предпоследний —
    следующий за ним. `TRUSTED_PROXY_COUNT` говорит, сколько таких дописываний
    наши; всё левее них — данные клиента и доверия не заслуживают. При нуле
    прокси заголовок игнорируется целиком и адрес берётся из сокета.
    """
    depth = settings.trusted_proxy_count
    if depth <= 0:
        return peer or None

    raw = headers.get(FORWARDED_FOR_HEADER)
    if raw:
        chain = [part for part in (_valid(item) for item in raw.split(",")) if part]
        if len(chain) >= depth:
            return chain[-depth]
        # Заголовок короче ожидаемой цепочки: либо запрос пришёл мимо прокси,
        # либо в цепочке мусор. И то и другое означает, что верить ей нельзя.
    return peer or None


def client_ip(request: Request) -> str | None:
    """Клиентский адрес запроса FastAPI."""
    return resolve_client_ip(request.headers, request.client.host if request.client else None)
