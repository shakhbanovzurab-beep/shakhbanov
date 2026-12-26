"""Как вести себя на чужом сайте: что читать можно и с какой частотой.

Читать `robots.txt` нас никто не обязывает: файл не средство защиты и ничего
не запрещает технически. Но издатель им говорит, чего не хочет, и машина,
которая берёт его материал, обязана это слышать — иначе разговор с изданием
однажды продолжится не через файл.

Выдержка между обращениями — из той же оперы, и она не теоретическая. Первый
прогон чтения ходил на Anthropic в шесть потоков и получил двадцать семь
отказов из ста пятидесяти: сайт принял нас за нагрузку, и был прав.

Одной паузы, впрочем, мало, и подобрать её раз и навсегда нельзя: у Anthropic
при паузе в две секунды всё равно 403, при шести — уже нет, а у большинства
изданий хватает одной. Гадать за каждого издателя — тупик, поэтому пауза не
угадывается, а слушается: отказ 403 или 429 означает «реже», и хост уходит в
остывание до конца прогона. Сколько страниц одного сайта брать за раз, решает
`ingest`.

Ответ кэшируется на час: у ленты, которую опрашивают каждые пять минут, иначе
на каждый опрос приходилось бы два запроса вместо одного.
"""

import asyncio
import urllib.robotparser
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Final
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.core.logging import get_logger
from app.features.news.fetch import USER_AGENT, FetchError, fetch

log = get_logger(__name__)

#: Сколько живёт разобранный файл. Издатели меняют его редко, а лишний запрос
#: на каждую страницу — это удвоение трафика к чужому серверу.
TTL: Final = timedelta(hours=1)

#: Наше имя в правилах. Совпадает с тем, чем представляемся при загрузке:
#: правило, написанное для нас, должно нас касаться.
AGENT: Final = "shakhbanov-news"

#: Правила, равносильные «сюда нельзя». Подставляются вместо закрытого файла:
#: у разборщика для этого есть поле, но оно не описано в разметке типов, а
#: полагаться на недокументированное здесь незачем — текст правил нагляднее.
_CLOSED: Final = ("User-agent: *", "Disallow: /")


#: Пауза между обращениями к одному хосту, если издатель не попросил другую.
DEFAULT_DELAY: Final = 2.0

#: Потолок на просьбу издателя. Встречается `Crawl-delay: 3600`, и соблюдать
#: его буквально означало бы читать один сайт сутками.
MAX_DELAY: Final = 10.0


@dataclass(slots=True)
class _Rules:
    """Разобранные правила одного хоста, срок годности и очередь к нему."""

    parser: urllib.robotparser.RobotFileParser
    until: datetime
    gate: asyncio.Lock = field(default_factory=asyncio.Lock)
    last: float = 0.0
    #: Сколько раз хост отказал нам за темп. Растёт паузу и, начиная с
    #: первого раза, закрывает хост до конца прогона.
    refusals: int = 0

    @property
    def delay(self) -> float:
        """Сколько ждать между обращениями к этому хосту."""
        asked = self.parser.crawl_delay(AGENT)
        base = min(float(asked), MAX_DELAY) if asked else DEFAULT_DELAY
        return float(min(base * 2**self.refusals, MAX_DELAY))


class Robots:
    """Кэш правил по хостам."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client
        self._cache: dict[str, _Rules] = {}

    async def allowed(self, url: str, now: datetime | None = None) -> bool:
        """Разрешает ли издатель читать эту страницу."""
        moment = now or datetime.now(UTC)
        host = self._host(url)

        rules = self._cache.get(host)
        if rules is None or rules.until <= moment:
            rules = _Rules(await self._load(host), moment + TTL)
            self._cache[host] = rules
        return rules.parser.can_fetch(AGENT, url)

    async def wait(self, url: str) -> None:
        """Выдерживает паузу перед обращением к хосту.

        Очередь на хост одна: параллельно читать несколько страниц одного
        сайта нельзя, даже соблюдая паузу, — именно так и набираются отказы.
        Разные хосты при этом идут одновременно, и общая скорость почти не
        страдает.
        """
        rules = self._cache.get(self._host(url))
        if rules is None:
            return
        async with rules.gate:
            loop = asyncio.get_running_loop()
            waited = loop.time() - rules.last
            if rules.last and waited < rules.delay:
                await asyncio.sleep(rules.delay - waited)
            rules.last = loop.time()

    def penalise(self, url: str) -> None:
        """Запоминает отказ за темп: дальше к этому хосту не ходим.

        Отказ — это ответ на вопрос, который мы не умеем задать иначе. Издатель
        не публикует свой предел в машиночитаемом виде, и единственный способ
        его узнать — услышать «нет» и отступить.
        """
        rules = self._cache.get(self._host(url))
        if rules is not None:
            rules.refusals += 1

    def cooling(self, url: str) -> bool:
        """Отказывал ли хост за этот прогон.

        Кандидаты, которых из-за этого не прочли, остаются нетронутыми и
        достанутся следующему прогону: отказ за темп — не приговор странице.
        """
        rules = self._cache.get(self._host(url))
        return rules is not None and rules.refusals > 0

    @staticmethod
    def _host(url: str) -> str:
        """Схема и хост: ключ, по которому живут правила и очередь."""
        parts = urlsplit(url)
        return f"{parts.scheme}://{parts.netloc}"

    async def _load(self, host: str) -> urllib.robotparser.RobotFileParser:
        """Загружает и разбирает `robots.txt` хоста."""
        parser = urllib.robotparser.RobotFileParser()
        address = urlunsplit((*urlsplit(host)[:2], "/robots.txt", "", ""))
        try:
            got = await fetch(address, client=self._client)
        except (FetchError, httpx.HTTPError) as exc:
            # Файл недоступен — читаем. Так же поступают все поисковые
            # краулеры: отсутствие правил не означает запрета.
            log.debug("news_robots_unreachable", host=host, error=str(exc))
            parser.parse([])
            return parser

        if got.status in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
            # Закрытый robots.txt означает закрытый сайт целиком — так это
            # описано в RFC 9309, и толковать иначе значит спорить с хозяином.
            parser.parse(_CLOSED)
            return parser
        if got.status >= httpx.codes.BAD_REQUEST:
            parser.parse([])
            return parser

        parser.parse(got.text().splitlines())
        return parser


def user_agent() -> str:
    """То, чем представляемся. Держится рядом с правилами не случайно.

    Имя в заголовке и имя в правилах обязаны совпадать: иначе издатель пишет
    запрет для нас, а мы читаем чужое разрешение.
    """
    return USER_AGENT
