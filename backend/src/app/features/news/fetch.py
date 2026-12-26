"""Выход в чужой интернет: единственное место, где конвейер ходит наружу.

Адреса сюда приходят из лент, а ленты — от чужих издателей. Поэтому запрос
не отдаётся клиенту как есть: сначала имя превращается в адрес, адрес
проверяется по списку запретных диапазонов, и соединение открывается уже к
проверенному адресу, а не к имени. Иначе домен, отвечающий сперва публичным
адресом, а через секунду — внутренним, увёл бы запрос внутрь периметра: до
Postgres, Redis и метаданных облака рукой подать, а ответ вернулся бы в
конвейер как содержимое новости.

Ограничения тут же: размер ответа, время, число перенаправлений и набор схем.
Каждое из них — про то, что чужая сторона может быть не только враждебной, но
и просто сломанной.
"""

import ipaddress
import socket
from dataclasses import dataclass
from typing import Final
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.core.logging import get_logger

log = get_logger(__name__)

#: Ходим только по вебу. `file://`, `gopher://` и прочее в новостной ленте
#: означают не источник, а попытку.
ALLOWED_SCHEMES: Final[frozenset[str]] = frozenset({"http", "https"})

#: Больше этого не читаем. Настоящая новостная страница вместе с разметкой
#: укладывается в единицы мегабайт; всё крупнее — либо не статья, либо ответ,
#: которым нас пытаются занять надолго.
MAX_BYTES: Final = 4 * 1024 * 1024

#: Перенаправления бывают законные (короткие ссылки, смена домена), но цепочка
#: длиннее трёх звеньев — признак петли или увода.
MAX_REDIRECTS: Final = 3

#: Сколько ждём ответа. Отдельно на соединение и на чтение: медленная отдача
#: по байту в секунду держала бы задачу часами.
TIMEOUT: Final = httpx.Timeout(connect=5.0, read=15.0, write=5.0, pool=5.0)

#: Представляемся честно, чтобы издатель мог нас узнать и при желании закрыть
#: доступ в robots.txt, а не гадать над анонимным трафиком.
USER_AGENT: Final = "shakhbanov-news/1.0 (+https://shakhbanov.org/about)"


class FetchError(Exception):
    """Загрузить не удалось. Причина в тексте, разбирать её не нужно."""


class BlockedError(FetchError):
    """Адрес запрещён правилами, а не отказом чужой стороны.

    Отдельный вид ошибки, потому что реакция разная: сетевой сбой повторяют,
    а запрещённый адрес повторять бессмысленно и незачем.
    """


@dataclass(frozen=True, slots=True)
class Fetched:
    """Ответ чужой стороны в том виде, в каком он нужен конвейеру."""

    url: str
    """Адрес после всех перенаправлений: канонизировать нужно именно его."""

    status: int
    body: bytes
    content_type: str
    etag: str | None
    modified: str | None

    @property
    def unchanged(self) -> bool:
        """Источник ответил «с прошлого раза ничего не менялось»."""
        return self.status == httpx.codes.NOT_MODIFIED

    def text(self) -> str:
        """Тело как текст.

        Кодировка берётся у httpx: он читает её из заголовка и разметки, а
        ошибки декодирования заменяются — обрыв на одном плохом байте посреди
        статьи хуже, чем потерянный символ.
        """
        return self.body.decode(_charset(self.content_type), errors="replace")


def _charset(content_type: str) -> str:
    """Кодировка из заголовка; по умолчанию — UTF-8."""
    for part in content_type.split(";")[1:]:
        key, _, value = part.strip().partition("=")
        if key.lower() == "charset" and value:
            return value.strip("\"'") or "utf-8"
    return "utf-8"


def _is_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Адрес принадлежит внешнему интернету.

    Проверяем разрешённое, а не запрещённое: список запретных диапазонов
    пришлось бы поддерживать вручную и он всё равно оказался бы неполным —
    достаточно вспомнить 169.254.169.254 у облачных метаданных или отображение
    IPv4 в IPv6. `is_global` отвечает на этот вопрос по реестрам IANA.
    """
    mapped = getattr(ip, "ipv4_mapped", None)
    return bool((mapped or ip).is_global)


def _addresses(host: str, port: int) -> list[str]:
    """Адреса имени, все до единого.

    Проверять нужно каждый: имя, отвечающее публичным и внутренним адресом
    сразу, пройдёт проверку по первому и уедет по второму.
    """
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except OSError as exc:
        raise FetchError(f"имя {host} не разрешается") from exc

    found = {str(info[4][0]) for info in infos}
    if not found:
        raise FetchError(f"имя {host} не разрешается")
    return sorted(found)


def _verified(url: str) -> tuple[str, str, str]:
    """Проверяет адрес и возвращает адрес соединения, имя хоста и порт.

    Возвращается именно IP, а не имя: соединение откроется к проверенному
    адресу, и повторного обращения к DNS — а значит, и возможности подменить
    ответ между проверкой и соединением — не будет.
    """
    parts = urlsplit(url)
    if parts.scheme not in ALLOWED_SCHEMES:
        raise BlockedError(f"схема {parts.scheme!r} запрещена")

    host = parts.hostname
    if not host:
        raise BlockedError("адрес без имени хоста")

    port = parts.port or (443 if parts.scheme == "https" else 80)
    resolved = _addresses(host, port)
    for address in resolved:
        if not _is_public(ipaddress.ip_address(address)):
            raise BlockedError(f"{host} указывает внутрь сети ({address})")

    return resolved[0], host, str(port)


async def _once(
    client: httpx.AsyncClient,
    url: str,
    headers: dict[str, str],
) -> httpx.Response:
    """Один запрос к проверенному адресу, без перенаправлений.

    Запрос уходит на IP, а имя едет в `Host` и в SNI: сертификат при этом
    проверяется против настоящего домена, а не против цифр.
    """
    address, host, port = _verified(url)
    parts = urlsplit(url)
    literal = f"[{address}]" if ":" in address else address
    target = urlunsplit((parts.scheme, f"{literal}:{port}", parts.path, parts.query, ""))

    request = client.build_request(
        "GET",
        target,
        headers={**headers, "Host": host},
        extensions={"sni_hostname": host},
    )
    return await client.send(request, stream=True, follow_redirects=False)


async def _read(response: httpx.Response) -> bytes:
    """Тело ответа не длиннее предела.

    Читаем кусками и обрываем на превышении: `Content-Length` может лгать, а
    заголовка может не быть вовсе.
    """
    chunks: list[bytes] = []
    size = 0
    async for chunk in response.aiter_bytes():
        size += len(chunk)
        if size > MAX_BYTES:
            raise FetchError(f"ответ длиннее {MAX_BYTES} байт")
        chunks.append(chunk)
    return b"".join(chunks)


async def fetch(
    url: str,
    *,
    client: httpx.AsyncClient,
    etag: str | None = None,
    modified: str | None = None,
) -> Fetched:
    """Загружает страницу или ленту, соблюдая условный запрос.

    `etag` и `modified` — то, что источник сказал в прошлый раз. Вернув на них
    304, он экономит и свой трафик, и наше время: у ленты, которая опрашивается
    каждые пять минут, так обходится без чтения тела большинство опросов.
    """
    headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, deflate"}
    if etag:
        headers["If-None-Match"] = etag
    if modified:
        headers["If-Modified-Since"] = modified

    seen = url
    for hop in range(MAX_REDIRECTS + 1):
        response = await _once(client, seen, headers)
        try:
            # Проверка на 304 обязана стоять раньше проверки на
            # перенаправление: httpx относит к перенаправлениям всю трёхсотую
            # сотню, а «с прошлого раза не менялось» — это 304, и без этой
            # строки ломался бы каждый успешный условный запрос.
            if response.status_code == httpx.codes.NOT_MODIFIED or not response.is_redirect:
                spent = response.status_code != httpx.codes.NOT_MODIFIED
                return Fetched(
                    url=seen,
                    status=response.status_code,
                    body=await _read(response) if spent else b"",
                    content_type=response.headers.get("content-type", ""),
                    etag=response.headers.get("etag"),
                    modified=response.headers.get("last-modified"),
                )
            location = response.headers.get("location", "")
        finally:
            await response.aclose()

        if not location:
            raise FetchError("перенаправление без адреса")
        seen = str(httpx.URL(seen).join(location))
        log.debug("news_fetch_redirect", hop=hop, to=seen)

    raise FetchError(f"больше {MAX_REDIRECTS} перенаправлений")
