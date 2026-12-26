"""Подпись запросов и уведомлений интернет-эквайринга Т-Банка.

Алгоритм — https://developer.tbank.ru/eacq/intro/developer/token: берутся
только параметры корневого уровня (вложенные `DATA`, `Receipt`, `Shops` и сам
`Token` не участвуют), к ним добавляется `Password`, пары сортируются по
ключу, значения склеиваются без разделителей, от строки берётся SHA-256.

Две детали, на которых интеграции ломаются молча:

- логические значения в строке — `true`/`false` строчными, как в JSON, а не
  `True`/`False`, как их напечатал бы Python;
- числа в уведомлении приходят числами JSON (`PaymentId`, `Amount`), и в
  строку они идут своими цифрами, без `.0` и без кавычек.

Оба примера из документации воспроизводятся тестом
`tests/payments/test_signing.py` до последнего символа хеша.
"""

import hashlib
import hmac
from collections.abc import Mapping
from typing import Final

TOKEN_FIELD: Final = "Token"  # noqa: S105 — имя поля протокола, не секрет
PASSWORD_FIELD: Final = "Password"  # noqa: S105 — имя поля протокола, не секрет


def _as_text(value: object) -> str:
    """Значение параметра так, как его видит банк при подписи."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _signed_fields(params: Mapping[str, object]) -> dict[str, str]:
    """Параметры, которые участвуют в подписи: корневые скаляры без `Token`."""
    return {
        key: _as_text(value)
        for key, value in params.items()
        if key != TOKEN_FIELD
        and value is not None
        and not isinstance(value, (Mapping, list, tuple))
    }


def make_token(params: Mapping[str, object], password: str) -> str:
    """Токен запроса: SHA-256 от значений, отсортированных по ключу."""
    fields = _signed_fields(params)
    fields[PASSWORD_FIELD] = password
    joined = "".join(fields[key] for key in sorted(fields))
    return hashlib.sha256(joined.encode()).hexdigest()


def verify_token(params: Mapping[str, object], password: str) -> bool:
    """Подлинно ли уведомление: присланный токен совпадает с вычисленным.

    Сравнение за постоянное время: побайтовое `==` выдаёт по времени ответа,
    сколько первых символов угадано, и токен подбирается по одному символу.
    """
    received = params.get(TOKEN_FIELD)
    if not isinstance(received, str) or not received:
        return False
    expected = make_token(params, password)
    return hmac.compare_digest(expected.encode(), received.lower().encode())
