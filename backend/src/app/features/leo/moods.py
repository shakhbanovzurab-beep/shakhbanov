"""Мысли Leo — строка под его именем в шапке панели.

Там стояла неизменная подпись «На связи · знает все статьи». Строка, которая
не меняется никогда, через день перестаёт читаться: глаз принимает её за
часть рамки. Поэтому Leo теперь думает вслух — короткой репликой о своём.

Реплики пишет отдельная бесплатная модель: они ничего не решают в работе
помощника, и платить за них токенами основной модели незачем.

Дважды одну и ту же мысль читателю не показывают: повтор выдаёт заготовку и
убивает всё впечатление. Поэтому пул накапливается, а у каждого браузера
свой список уже показанных — мысль попадает в него в тот момент, когда
уходит читателю. Новую партию просят тогда, когда непоказанных осталось
мало, а не по расписанию: пока читателю есть что показать, тревожить
провайдера незачем.

Пока пула нет, шапка показывает запасную мысль из списка ниже: пустой она
оставаться не должна, даже когда провайдер недоступен.
"""

import hashlib
import json
import re
import secrets

from redis.asyncio import Redis

from app.core.config import settings
from app.core.errors import DomainError
from app.core.logging import get_logger
from app.features.leo.llm import OpenRouterClient
from app.shared.enums import Locale

log = get_logger(__name__)

# Пул копится, а не переписывается: чем он больше, тем дольше читателю есть
# что показать без повторов. Потолок держит его в разумных размерах.
POOL_LIMIT = 300
POOL_TTL_SECONDS = 30 * 24 * 3600
# Сколько непоказанных мыслей считается запасом. Ниже — просим новых.
LOW_WATER = 5
# Замок от толпы: пока один запрос ходит к модели, остальные не идут следом.
LOCK_TTL_SECONDS = 120
# Список показанного живёт дольше любого разумного перерыва между визитами.
SEEN_TTL_SECONDS = 90 * 24 * 3600
BATCH_SIZE = 20
# В строку шапки помещается около тридцати пяти знаков. Модель просят
# укладываться в них, а порог отбраковки чуть выше: мысль на два слова длиннее
# перенесётся на вторую строку, и это лучше, чем потерять её целиком.
MAX_LENGTH = 44

_PERSONA = {
    Locale.RU: (
        "Ты Leo — маскот блога о данных и машинном обучении. Ты думаешь вслух: "
        "коротко, каждый раз по-разному и всегда о своём. То бытовое наблюдение, "
        "то внезапный вопрос, то мечта, то самоирония, то любопытный факт. Это не "
        "советы читателю и не реклама блога, а живая реплика существа, которому "
        "что-то пришло в голову."
    ),
    Locale.EN: (
        "You are Leo, the mascot of a blog about data and machine learning. You think "
        "out loud: briefly, differently every time, and always about your own thing. A "
        "small observation, a sudden question, a daydream, a bit of self-irony, an odd "
        "fact. Not advice to the reader and not a pitch for the blog — just a living "
        "creature saying what came to mind."
    ),
}

_TASK = {
    Locale.RU: (
        f"Придумай {BATCH_SIZE} таких мыслей на русском. Каждая — одна строка не "
        "длиннее 36 знаков, с заглавной буквы, все разные по теме и настроению, без "
        "кавычек, хештегов и эмодзи. Ответь только JSON-массивом строк."
    ),
    Locale.EN: (
        f"Write {BATCH_SIZE} such thoughts in English. Each is one line of at most 36 "
        "characters, starting with a capital letter, all different in mood and "
        "subject, with no quotes, hashtags or emoji. Answer with a JSON array of "
        "strings only."
    ),
}

# Запасные мысли: показываются, пока пул пуст. Их немного и они написаны
# руками — это не подмена генерации, а страховка от пустой шапки.
FALLBACK = {
    Locale.RU: (
        "Кажется, я где-то оставил половину мысли.",
        "Интересно, снятся ли графикам ровные линии.",
        "Пойду подумаю. Или просто посижу.",
        "У данных сегодня хорошее настроение.",
    ),
    Locale.EN: (
        "I think I left half a thought somewhere.",
        "Do charts dream of straight lines?",
        "Off to think. Or maybe just to sit.",
        "The data is in a good mood today.",
    ),
}

# Модель любит обернуть JSON в ограду — снимаем её перед разбором.
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)
_CYRILLIC = re.compile(r"[А-Яа-яЁё]")
_LATIN = re.compile(r"[A-Za-z]")
# Строка списка: маркер и нумерация, если модель ответила не JSON.
_BULLET = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s*")


class MoodService:
    """Пул мыслей Leo: выдача без повторов и пополнение через модель."""

    def __init__(self, redis: Redis, llm: OpenRouterClient | None = None) -> None:
        self._redis = redis
        self._llm = llm or OpenRouterClient()

    async def take(self, locale: Locale, viewer: str | None) -> str:
        """Мысль, которой этот читатель ещё не видел.

        Показанное запоминается здесь же: мысль уходит читателю и в тот же
        момент попадает в его список — второй раз она ему не достанется.
        Когда непоказанных не осталось, выручают запасные; они тоже
        отмечаются, поэтому и в этом случае повтора не будет, пока список не
        кончится совсем.
        """
        seen = await self._seen(locale, viewer)
        unseen = sorted(await self._pool(locale) - seen)
        if not unseen:
            unseen = sorted(set(FALLBACK[locale]) - seen) or list(FALLBACK[locale])

        thought = secrets.choice(unseen)
        await self._remember(locale, viewer, thought)
        return thought

    async def refill_if_needed(self, locale: Locale, viewer: str | None) -> None:
        """Просит у модели новых мыслей, если этому читателю их скоро не хватит.

        Вызывается фоном после ответа: читатель не ждёт провайдера, а замок
        не даёт нескольким запросам пойти к нему одновременно.
        """
        seen = await self._seen(locale, viewer)
        if len(await self._pool(locale) - seen) >= LOW_WATER:
            return
        if not await self._redis.set(_lock_key(locale), "1", ex=LOCK_TTL_SECONDS, nx=True):
            return

        try:
            thoughts = await self._generate(locale)
        except (DomainError, OSError, ValueError) as error:
            # Провайдер молчит — шапка проживёт на том, что есть, а замок
            # придержит следующую попытку.
            log.warning("leo.mood.refill_failed", locale=locale.value, error=str(error))
            return

        await self._store(locale, thoughts)

    async def _store(self, locale: Locale, thoughts: list[str]) -> None:
        """Добавляет новые мысли в пул, не давая ему разрастаться."""
        if not thoughts:
            return

        key = _pool_key(locale)
        await self._redis.sadd(key, *thoughts)
        await self._redis.expire(key, POOL_TTL_SECONDS)

        excess = int(await self._redis.scard(key)) - POOL_LIMIT
        if excess > 0:
            # Вытесняются случайные: показанные всё равно отфильтруются
            # списком читателя, а порядка у пула нет.
            await self._redis.spop(key, excess)

    async def _pool(self, locale: Locale) -> set[str]:
        """Мысли из кэша. Недоступный Redis — не повод ронять шапку."""
        return await self._members(_pool_key(locale), locale)

    async def _seen(self, locale: Locale, viewer: str | None) -> set[str]:
        """Что этот читатель уже видел. Без идентификатора — ничего."""
        if viewer is None:
            return set()
        return await self._members(_seen_key(locale, viewer), locale)

    async def _members(self, key: str, locale: Locale) -> set[str]:
        try:
            raw = await self._redis.smembers(key)
        except (OSError, RuntimeError) as error:
            log.warning("leo.mood.cache_failed", locale=locale.value, error=str(error))
            return set()
        # Клиент заведён с decode_responses, но по типам отдаёт и bytes.
        return {item if isinstance(item, str) else item.decode() for item in raw}

    async def _remember(self, locale: Locale, viewer: str | None, thought: str) -> None:
        """Отмечает мысль показанной этому читателю."""
        if viewer is None:
            return
        key = _seen_key(locale, viewer)
        try:
            await self._redis.sadd(key, thought)
            await self._redis.expire(key, SEEN_TTL_SECONDS)
        except (OSError, RuntimeError) as error:
            # Не записали — читатель однажды увидит повтор. Это мелочь рядом
            # с пятисоткой в шапке.
            log.warning("leo.mood.seen_failed", locale=locale.value, error=str(error))

    async def _generate(self, locale: Locale) -> list[str]:
        """Спрашивает у модели новую партию мыслей."""
        completion = await self._llm.complete(
            [
                {"role": "system", "content": _PERSONA[locale]},
                {"role": "user", "content": _TASK[locale]},
            ],
            model=settings.leo_mood_model,
            # Высокая температура здесь и есть смысл задачи: одинаковые мысли
            # ничем не лучше одинаковой подписи.
            temperature=1.15,
            max_tokens=1200,
        )
        return _parse(completion.content, locale)


def _pool_key(locale: Locale) -> str:
    """Ключ пула. Версия в имени: формат значения может смениться."""
    return f"leo:mood:pool:v3:{locale.value}"


def _lock_key(locale: Locale) -> str:
    return f"leo:mood:lock:v2:{locale.value}"


def _seen_key(locale: Locale, viewer: str) -> str:
    """Ключ списка показанного. Идентификатор хешируется: в Redis он не нужен."""
    digest = hashlib.sha256(viewer.encode()).hexdigest()[:16]
    return f"leo:mood:seen:v2:{locale.value}:{digest}"


def _parse(answer: str, locale: Locale) -> list[str]:
    """Разбирает ответ модели в список мыслей.

    JSON — то, что просили, но модель иногда отвечает списком строк. Разбор
    принимает оба вида: мысли не стоят того, чтобы терять партию из-за
    забытых скобок.
    """
    body = _FENCE.sub("", answer).strip()
    try:
        return _thoughts(json.loads(body), locale)
    except json.JSONDecodeError:
        return _thoughts(body.split("\n"), locale)


def _thoughts(items: object, locale: Locale) -> list[str]:
    """Чистит список мыслей, отбрасывая негодные и повторы."""
    if not isinstance(items, list):
        return []

    seen: dict[str, None] = {}
    for item in items:
        thought = _clean(item, locale)
        if thought:
            seen.setdefault(thought, None)
    return list(seen)


def _clean(item: object, locale: Locale) -> str | None:
    """Приводит одну мысль к виду для шапки или отбраковывает её.

    Мысль не на языке пула отбраковывается: модель, которую просили писать
    по-английски, иногда сбивается на русский, и такая мысль в шапке
    английской версии — чужой язык на самом видном месте.
    """
    if not isinstance(item, str):
        return None
    thought = _BULLET.sub("", item).strip().strip('",').strip()
    if not thought or len(thought) > MAX_LENGTH or not _in_script(thought, locale):
        return None
    return thought


def _in_script(thought: str, locale: Locale) -> bool:
    """Написана ли мысль алфавитом своей версии.

    Мысль короткая — три-пять слов, — и доля букв по ней не меряется: одно
    английское слово в русской фразе перевешивало бы. Поэтому правило
    алфавитное: английская мысль без единой кириллической буквы, русская — с
    кириллицей больше, чем с латиницей.
    """
    cyrillic, latin = len(_CYRILLIC.findall(thought)), len(_LATIN.findall(thought))
    if locale == Locale.EN:
        return cyrillic == 0
    return cyrillic > latin
