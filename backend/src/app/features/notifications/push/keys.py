"""Ключи VAPID: чтение из настроек и выпуск новой пары.

Новая пара печатается командой, а не заводится автоматически при старте:
ключ, сгенерированный процессом, умер бы вместе с контейнером, и все
подписки читателей перестали бы приниматься службами доставки молча.

    docker compose run --rm api python -m app.features.notifications.push.keys
"""

import sys
from functools import cache

from app.core.config import settings
from app.features.notifications.push.crypto import VapidKeys


def is_enabled() -> bool:
    """Настроен ли push на сервере: без ключей VAPID отправлять нечем."""
    return bool(settings.vapid_public_key and settings.vapid_private_key)


@cache
def vapid() -> VapidKeys:
    """Пара ключей отправителя из настроек.

    Открытый ключ выводится из закрытого и сверяется с объявленным: пара,
    собранная из двух разных выпусков, подписывала бы отправки ключом,
    которого ни одна подписка не знает, — и служба отвечала бы 403 на всё.
    """
    secret = settings.vapid_private_key
    if secret is None or not settings.vapid_public_key:
        message = "VAPID не настроен"
        raise RuntimeError(message)
    keys = VapidKeys.from_private(secret.get_secret_value())
    if keys.public != settings.vapid_public_key:
        message = "VAPID_PUBLIC_KEY не соответствует VAPID_PRIVATE_KEY"
        raise RuntimeError(message)
    return keys


def main() -> None:
    """Печатает новую пару для `.env`."""
    keys, private = VapidKeys.generate()
    sys.stdout.write(f"VAPID_PUBLIC_KEY={keys.public}\nVAPID_PRIVATE_KEY={private}\n")


if __name__ == "__main__":
    main()
