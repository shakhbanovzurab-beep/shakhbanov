"""Запечатывание подписки устройства и подпись для списка устройств."""

import json
from dataclasses import dataclass
from hashlib import sha256
from typing import Final

from user_agents import parse as parse_user_agent

from app.core.secrets import seal, unseal

_LABEL_CHARS: Final = 80


@dataclass(frozen=True, slots=True)
class Device:
    """Адрес подписки и ключи шифрования одного браузера."""

    endpoint: str
    p256dh: str
    auth: str

    @property
    def keys(self) -> tuple[str, str]:
        """Пара ключей в порядке, которого ждёт шифрование."""
        return self.p256dh, self.auth

    def sealed(self) -> str:
        """Запечатанный вид для базы."""
        return seal(json.dumps({"e": self.endpoint, "p": self.p256dh, "a": self.auth}))


def endpoint_hash(endpoint: str) -> str:
    """Отпечаток адреса: по нему ищется и сверяется подписка."""
    return sha256(endpoint.encode()).hexdigest()


def open_sealed(sealed: str) -> Device | None:
    """Устройство из базы; `None`, если печать не наша или испорчена.

    Такое случается после смены `SECRET_KEY`: подписку уже не прочесть, и
    единственное честное действие — удалить её, а браузер подпишется заново
    при следующем визите в кабинет.
    """
    raw = unseal(sealed)
    if raw is None:
        return None
    try:
        data = json.loads(raw)
        return Device(endpoint=str(data["e"]), p256dh=str(data["p"]), auth=str(data["a"]))
    except (ValueError, KeyError, TypeError):
        return None


def device_label(user_agent: str | None) -> str:
    """«Chrome · Android» из User-Agent: читатель узнаёт устройство, а мы не храним UA."""
    if not user_agent:
        return "—"
    agent = parse_user_agent(user_agent[:512])
    browser = agent.browser.family or "Browser"
    system = agent.os.family or ""
    label = f"{browser} · {system}" if system and system != "Other" else browser
    return label[:_LABEL_CHARS]
