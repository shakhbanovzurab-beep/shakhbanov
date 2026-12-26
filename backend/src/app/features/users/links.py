"""Ссылки профиля на внешние площадки: разбор, проверка и приведение к виду.

Читатель приносит их как придётся: `@name`, `name`, `t.me/name`,
`https://x.com/name?utm_source=…`. Хранить эту разноголосицу нельзя — страница
профиля показывает ссылки рядом, и половина из них не открывалась бы.

Проверка здесь не косметическая, а защитная. Поле профиля видно всем, кто
открыл страницу читателя, и без списка разрешённых площадок в нём оказались бы
`javascript:` и адреса, притворяющиеся нашими. Поэтому: схема только `https`,
хост — из списка площадки, строка запроса и якорь отбрасываются целиком, а имя
пользователя проверяется по набору символов, а не «на глаз».
"""

from dataclasses import dataclass
from typing import Final
from urllib.parse import urlsplit

MAX_LINK_LENGTH: Final = 200
# Имя пользователя площадки: буквы, цифры и разделители. Пробелов и слэшей
# здесь быть не может — они означают, что читатель принёс адрес, а не имя.
_HANDLE_ALPHABET: Final = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-",
)
_HANDLE_MAX_LENGTH: Final = 64


@dataclass(frozen=True, slots=True)
class Network:
    """Площадка: чем её узнать и во что превращается голое имя."""

    key: str
    title: str
    #: Домены площадки. Поддомен засчитывается: `ru.linkedin.com` — тот же сайт.
    domains: tuple[str, ...]
    #: Начало адреса, если читатель ввёл только имя пользователя.
    prefix: str


NETWORKS: Final[tuple[Network, ...]] = (
    Network(
        key="telegram",
        title="Telegram",
        domains=("t.me", "telegram.me"),
        prefix="https://t.me/",
    ),
    Network(
        key="github",
        title="GitHub",
        domains=("github.com",),
        prefix="https://github.com/",
    ),
    Network(
        key="linkedin",
        title="LinkedIn",
        domains=("linkedin.com",),
        prefix="https://www.linkedin.com/in/",
    ),
    Network(
        key="x",
        title="X",
        domains=("x.com", "twitter.com"),
        prefix="https://x.com/",
    ),
)

_BY_KEY: Final[dict[str, Network]] = {network.key: network for network in NETWORKS}


class LinkError(ValueError):
    """Ссылка не годится: чужой адрес, чужая площадка или мусор вместо имени."""


def _canonical_host(host: str, network: Network) -> str:
    """Хост площадки без `www.` — или отказ, если хост не её.

    Поддомен засчитывается: `ru.linkedin.com` — тот же сайт. А вот
    `t.me.example.org` — нет, и проверка идёт по границе точки, а не по
    вхождению подстроки: без этого чужой домен, начинающийся с нашего имени,
    сходил бы за свой.
    """
    host = host.removeprefix("www.")
    if any(host == domain or host.endswith(f".{domain}") for domain in network.domains):
        return host
    raise LinkError(f"{network.title}: это адрес не {network.title}")


def _from_handle(value: str, network: Network) -> str:
    """Голое имя пользователя превращает в адрес площадки."""
    handle = value.removeprefix("@")
    if not handle or len(handle) > _HANDLE_MAX_LENGTH:
        raise LinkError(f"{network.title}: имя пользователя пустое или слишком длинное")
    if not set(handle) <= _HANDLE_ALPHABET:
        raise LinkError(f"{network.title}: в имени пользователя недопустимые символы")
    return f"{network.prefix}{handle}"


def _from_url(value: str, network: Network) -> str:
    """Адрес приводит к каноничному виду или отвергает.

    Строка запроса и якорь отбрасываются: в них приезжают метки рекламных
    кампаний из адресной строки, а к самому профилю они отношения не имеют.
    """
    parts = urlsplit(value if "//" in value else f"https://{value}")
    if parts.scheme not in {"http", "https"}:
        raise LinkError(f"{network.title}: адрес должен начинаться с https")
    # `hostname` уже без порта и в нижнем регистре; логин с паролем в адресе
    # (`https://evil@t.me/…`) он не вернёт — им и притворяются чужие ссылки.
    host = _canonical_host(parts.hostname or "", network)
    path = parts.path.rstrip("/")
    if not path or path == "/":
        raise LinkError(f"{network.title}: в адресе нет имени пользователя")
    return f"https://{host}{path}"


def normalise(key: str, raw: str) -> str:
    """Приводит одну ссылку к виду, в котором её можно показать и открыть."""
    network = _BY_KEY.get(key)
    if network is None:
        raise LinkError(f"Неизвестная площадка: {key}")
    value = raw.strip()
    if len(value) > MAX_LINK_LENGTH:
        raise LinkError(f"{network.title}: ссылка длиннее {MAX_LINK_LENGTH} символов")
    if "/" in value or ":" in value:
        return _from_url(value, network)
    return _from_handle(value, network)


def clean(links: dict[str, str]) -> dict[str, str]:
    """Проверяет весь набор разом и раскладывает его в порядке площадок.

    Пустая строка означает «убрать ссылку»: форма профиля присылает все поля,
    и очищенное поле обязано стирать сохранённое, а не молча его сохранять.
    """
    unknown = set(links) - set(_BY_KEY)
    if unknown:
        raise LinkError(f"Неизвестные площадки: {', '.join(sorted(unknown))}")
    return {
        network.key: normalise(network.key, links[network.key])
        for network in NETWORKS
        if links.get(network.key, "").strip()
    }
