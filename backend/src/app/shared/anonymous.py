"""Идентификатор гостя: выдача и закрепление в cookie.

Гость — не «никто». Диалог с агентом и накопленное поведение принадлежат
конкретному браузеру, и у этой принадлежности должен быть носитель. Раньше
носителем был заголовок `X-Anonymous-Id`, который клиент присылал сам: любое
значение принималось как есть, поэтому «владение» диалогом сводилось к тому,
что обратившийся назвал чужой идентификатор.

Здесь идентификатор выдаёт сервер и кладёт в httpOnly-cookie. Заголовок больше
не принимается: подписанного значения у клиента нет, а неподписанному верить
нельзя.
"""

import secrets
from typing import Final

from fastapi import Response

ANONYMOUS_COOKIE: Final = "shk_aid"
# Год: идентификатор гостя переживает сессию браузера, иначе история чтения
# рассыпается на каждом закрытии вкладки.
ANONYMOUS_COOKIE_MAX_AGE: Final = 60 * 60 * 24 * 365
# 24 байта энтропии: подобрать чужой идентификатор перебором невозможно.
_ENTROPY_BYTES: Final = 24


def new_anonymous_id() -> str:
    """Новый идентификатор гостя."""
    return secrets.token_urlsafe(_ENTROPY_BYTES)


def remember(response: Response, anonymous_id: str, *, secure: bool) -> None:
    """Закрепляет идентификатор гостя в cookie."""
    response.set_cookie(
        ANONYMOUS_COOKIE,
        anonymous_id,
        max_age=ANONYMOUS_COOKIE_MAX_AGE,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
