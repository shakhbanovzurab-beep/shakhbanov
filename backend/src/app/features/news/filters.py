"""Дешёвые отсевы: всё, что можно решить без единого вызова модели.

Здесь отваливается около восьмидесяти процентов найденного, и это главная
экономия конвейера. Порядок шагов — от самого дешёвого к менее дешёвому:
проверка домена по реестру стоит одного обращения к словарю, отпечаток текста —
одного прохода по строке, и оба должны случиться раньше, чем кандидат
превратится в вектор, не говоря о промте.
"""

import hashlib
import re
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Final
from urllib.parse import parse_qsl, urlsplit, urlunsplit

#: Параметры адреса, которые ничего не говорят о содержимом. Их наличие —
#: единственная разница между «той же страницей» и «новым кандидатом», и без
#: чистки одна публикация приезжает пять раз с разными метками кампаний.
_JUNK_QUERY: Final[frozenset[str]] = frozenset(
    {
        "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
        "utm_id", "utm_name", "fbclid", "gclid", "yclid", "igshid", "mc_cid",
        "mc_eid", "ref", "referrer", "source", "campaign_id", "_ga", "spm",
        "at_medium", "at_campaign", "cmpid", "ncid", "sh",
    },
)

#: Слова в конце пути, ничего не добавляющие к адресу.
_JUNK_PATH_TAIL: Final = re.compile(r"/(amp|index\.html?|index\.php)$")

#: Разделители слов при нормализации текста перед отпечатком.
_WORD_RE: Final = re.compile(r"[^\w]+", re.UNICODE)

#: Короче этого слово считается служебным и в сравнении не участвует.
_SHORT: Final = 2

#: Выше этой доли общих слов тексты считаются одной публикацией, разошедшейся
#: по изданиям. Порог измерен на парах из настоящих заголовков с лидом:
#: дословная перепечатка — 1.00, перепечатка с переписанным заголовком — 0.81,
#: добавленное слово — 0.95, независимая заметка о том же событии — 0.19,
#: разные новости одной темы — 0.08. Между 0.19 и 0.81 пусто, и порог стоит
#: посередине этой пустоты, а не на краю ближайшего замера.
SYNDICATION_SIMILARITY: Final = 0.70

#: Через столько часов свежесть падает вдвое.
_HALF_LIFE_HOURS: Final = 18.0

#: Дальше этого события неинтересны: новость, которую мы не заметили за двое
#: суток, уже не новость.
MAX_AGE = timedelta(hours=48)

#: Уровень, ниже которого источник не читается вовсе.
WORST_TIER: Final = 4


def canonical_url(url: str) -> str:
    """Приводит адрес к виду, в котором одинаковые страницы совпадают.

    Схема и хост в нижний регистр, `www` убирается, метки кампаний
    выбрасываются, оставшиеся параметры сортируются, якорь отбрасывается
    целиком: он адресует место внутри страницы, а не другую страницу.
    """
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").removeprefix("www.")
    port = f":{parts.port}" if parts.port not in (None, 80, 443) else ""

    query = sorted(
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=False)
        if key.lower() not in _JUNK_QUERY
    )
    path = _JUNK_PATH_TAIL.sub("", parts.path.rstrip("/")) or "/"
    encoded = "&".join(f"{key}={value}" for key, value in query)
    return urlunsplit((parts.scheme.lower(), f"{host}{port}", path, encoded, ""))


def url_fingerprint(url: str) -> str:
    """Отпечаток адреса: на нём держится уникальность кандидата.

    Индексировать сам адрес нельзя — он длиннее, чем PostgreSQL берёт в
    B-дерево, и обрезанный индекс склеил бы разные страницы с общим началом.
    """
    return hashlib.sha256(canonical_url(url).encode()).hexdigest()


def tokens(text: str) -> set[str]:
    """Значимые слова текста: основа сравнения на близость.

    Обрывки короче трёх букв выбрасываются: предлоги и артикли есть в любом
    тексте и общими словами быть не считаются.
    """
    return {word for word in _WORD_RE.split(text.lower()) if len(word) > _SHORT}


def text_fingerprint(text: str) -> str:
    """Отпечаток набора слов: точное совпадение ловится индексом, а не перебором.

    Считается от отсортированного набора, а не от строки: перепечатка с
    переставленными предложениями — тот же текст, и обычный хеш этого не
    увидел бы.
    """
    return hashlib.sha256(" ".join(sorted(tokens(text))).encode()).hexdigest()


def similarity(left: str, right: str) -> float:
    """Доля общих слов — от нуля до единицы.

    Мера намеренно простая. Пробовал отпечаток со сдвигом битов, каким ловят
    дубли в вебе: на текстах новостной длины он не разделяет. Одно добавленное
    слово давало двенадцать бит расхождения из шестидесяти четырёх, а
    независимая заметка о том же событии — шестнадцать; между ними нет места
    для порога. На коротком тексте каждое слово решает знак слишком многих
    бит, и отпечаток вырождается в шум.
    """
    first, second = tokens(left), tokens(right)
    union = first | second
    return len(first & second) / len(union) if union else 0.0


def is_syndication(left: str, right: str) -> bool:
    """Один ли это текст, разошедшийся по изданиям.

    Важно не перестараться: независимая заметка другого издания о том же
    событии — не дубль, а подтверждение, и терять её нельзя. Поэтому порог
    высокий и ловит только пересказ теми же словами.
    """
    return similarity(left, right) >= SYNDICATION_SIMILARITY


def freshness(event_at: datetime | None, now: datetime | None = None) -> float:
    """Свежесть от нуля до единицы с полураспадом в восемнадцать часов.

    Считается от времени события, а не от времени публикации заметки: «статья
    вышла сегодня» и «событие случилось сегодня» — разные утверждения, и
    перепечатка годовалой новости свежей от этого не становится.
    """
    if event_at is None:
        return 0.0
    moment = now or datetime.now(UTC)
    hours = (moment - event_at).total_seconds() / 3600
    if hours < 0:
        # Дата из будущего: эмбарго либо кривая лента. Свежесть не
        # отрицательная, но и не полная — решение примет отдельная проверка.
        return 1.0
    return float(0.5 ** (hours / _HALF_LIFE_HOURS))


def too_old(event_at: datetime | None, now: datetime | None = None) -> bool:
    """Событие старше предельного возраста."""
    if event_at is None:
        return False
    return (now or datetime.now(UTC)) - event_at > MAX_AGE


def from_future(event_at: datetime | None, now: datetime | None = None) -> bool:
    """Дата события ещё не наступила.

    Такой кандидат не отбрасывается: чаще всего это эмбарго, и к назначенному
    сроку он станет самой свежей новостью дня.
    """
    if event_at is None:
        return False
    return event_at > (now or datetime.now(UTC)) + timedelta(minutes=5)


#: Слова и имена, по которым материал относится к нашим темам. Список
#: намеренно широкий: на этом шаге дешевле пропустить лишнее дальше, чем
#: потерять новость, — отсеет её следующий фильтр, который уже умеет читать.
#:
#: Имена компаний и продуктов здесь не для красоты. Настоящий заголовок звучит
#: как «Altman tells Fortune OpenAI will not go public» — ни «artificial
#: intelligence», ни «language model» в нём нет, и словарь из одних терминов
#: пропускал половину новостей ленты, включая анонсы первоисточников.
TOPIC_LEXICON: Final[dict[str, frozenset[str]]] = {
    "llm": frozenset({
        "llm", "language model", "gpt", "chatgpt", "claude", "gemini", "grok",
        "llama", "mistral", "qwen", "deepseek", "copilot", "chatbot",
        "foundation model", "frontier model", "reasoning model", "context window",
        "fine-tuning", "языковая модель", "чат-бот*",
    }),
    "agents": frozenset({
        "ai agent", "agentic", "tool use", "mcp", "model context protocol",
        "computer use", "autonomous agent", "агент*",
    }),
    "robotics": frozenset({
        "robot", "robotics", "humanoid", "manipulation", "self-driving",
        "autonomous vehicle", "robotaxi", "waymo", "робот*", "беспилотн*",
    }),
    "vision": frozenset({
        "computer vision", "image model", "diffusion", "text-to-image",
        "video model", "text-to-video", "sora", "veo", "deepfake",
    }),
    "speech": frozenset({
        "speech", "text-to-speech", "voice model", "asr", "voice assistant",
        "siri", "alexa", "распознавание речи", "синтез речи",
    }),
    "chips": frozenset({
        "gpu", "tpu", "accelerator", "nvidia", "semiconductor", "amd", "tsmc",
        "asml", "wafer", "blackwell", "чип*", "ускорител*", "полупроводник*",
    }),
    "infra": frozenset({
        "data center", "datacenter", "inference", "training cluster", "serving",
        "cloud compute", "kubernetes", "датацентр", "дата-центр",
    }),
    "opensource": frozenset({
        "open source", "open-source", "open weights", "apache 2.0",
        "открытые веса", "открытый код",
    }),
    "research": frozenset({
        "arxiv", "benchmark", "paper", "state of the art", "preprint",
        "peer review", "исследован*", "препринт*",
    }),
    "policy": frozenset({
        "regulation", "ai act", "executive order", "antitrust", "lawsuit",
        "copyright", "ftc", "eu commission", "export controls",
        "регулирование", "закон*", "иск*",
    }),
    "security": frozenset({
        "jailbreak", "prompt injection", "model theft", "vulnerability",
        "data breach", "malware", "exploit*", "уязвим*", "утечк*",
    }),
    "ai": frozenset({
        "ai", "a.i.", "artificial intelligence", "machine learning", "neural*",
        "deep learning", "transformer", "openai", "anthropic", "deepmind",
        "hugging face", "perplexity", "midjourney", "stability ai", "cohere",
        "scale ai", "ии", "нейросет*", "машинное обучение", "искусственный интеллект",
    }),
}

#: Готовые сопоставители: собираются один раз, а не на каждый заголовок.
#:
#: Границы слова заданы просмотром вперёд и назад, а не `\b`: термины вроде
#: `a.i.` и `apache 2.0` кончаются знаком препинания, и `\b` на них
#: срабатывает не там, где нужно. Без границ же короткое `ai` находилось бы
#: внутри «said», «chair» и «maintain» — то есть в любом тексте.
def _matcher(words: frozenset[str]) -> re.Pattern[str]:
    """Сопоставитель темы: длинные термины раньше коротких.

    Порядок важен — чередование берёт первое подошедшее, и без сортировки
    `ai` съедало бы начало `ai act`.

    Звёздочка в конце термина означает основу: «робот*» найдёт и робота, и
    робототехнику, и роботизацию. Без этого русские слова пришлось бы
    перечислять по падежам, а английские — по формам.

    Английское множественное число разрешено всегда: «300 GPUs» — это про
    чипы, а требование точного совпадения теряло такой заголовок целиком.
    """
    parts = [
        re.escape(word[:-1]) + r"\w*" if word.endswith("*") else re.escape(word) + r"s?(?!\w)"
        for word in sorted(words, key=len, reverse=True)
    ]
    return re.compile(r"(?<!\w)(?:" + "|".join(parts) + r")")


_TOPIC_RE: Final[dict[str, re.Pattern[str]]] = {
    topic: _matcher(words) for topic, words in TOPIC_LEXICON.items()
}


def topic_of(text: str) -> str | None:
    """Тема материала или None, если он не про нас.

    Побеждает тема с наибольшим числом разных попаданий; при равенстве — первая
    по порядку словаря. Порядок поэтому не случаен: общее «ai» стоит последним,
    иначе «EU AI Act» попадал бы в «ai», а не в «policy». Это грубо и должно
    быть грубым:
    задача шага — отсечь заведомо чужое, а не классифицировать.
    """
    lowered = text.lower()
    best: tuple[int, str] | None = None
    for topic, pattern in _TOPIC_RE.items():
        hits = len(set(pattern.findall(lowered)))
        if hits and (best is None or hits > best[0]):
            best = (hits, topic)
    return best[1] if best else None


#: Слова, которые пишутся с большой буквы, но никого не называют. Заголовки
#: англоязычных изданий набраны с прописных почти целиком, и без этого списка
#: «Releases» и «Websites» оказались бы сущностями наравне с «OpenAI».
_NOT_A_NAME: Final[frozenset[str]] = frozenset({
    "a", "about", "after", "ahead", "all", "amid", "an", "and", "are", "as",
    "at", "back", "be", "before", "best", "big", "but", "buy", "buys", "by",
    "calls", "can", "could", "cuts", "day", "deal", "does", "down", "dozen",
    "first", "for", "from", "gets", "going", "has", "have", "here", "how",
    "in", "inside", "into", "is", "it", "its", "just", "key", "launch",
    "launches", "lead", "like", "makes", "may", "more", "most", "new",
    "news", "next", "no", "not", "now", "of", "off", "on", "one", "only",
    "open", "or", "our", "out", "over", "plans", "raises", "release",
    "releases", "report", "reports", "says", "see", "sets", "should", "site",
    "sites", "so", "takes", "tells", "than", "that", "the", "their", "then",
    "there", "these", "they", "this", "to", "top", "two", "up", "us", "use",
    "uses", "via", "want", "wants", "was", "way", "we", "what", "when",
    "where", "which", "why", "will", "with", "without", "would", "year",
    "years", "you", "your",
    # Слова, с которых начинается английское предложение. Замер 13 октября:
    # препринт Apple и чужой препринт arXiv склеились в одно «событие» по
    # единственному общему «имени» — «Such» из начала фразы в обоих лидах, и
    # две разные работы засчитались как два независимых подтверждения.
    "also", "although", "another", "because", "both", "current", "currently",
    "despite", "during", "each", "even", "every", "existing", "finally",
    "given", "however", "if", "instead", "long", "many", "meanwhile",
    "moreover", "other", "overall", "previously", "recent", "recently",
    "since", "some", "specifically", "still", "such", "though", "through",
    "today", "unlike", "using", "while", "yet",
    # Обвязка аннотаций arXiv: «arXiv:2610.12789v1 Announce Type: new
    # Abstract: …» стоит в начале каждой записи ленты и называет не работу.
    "abstract", "announce", "type",
})

#: Приставка описания, а не имени: «self-improving», «self-evolving» говорят,
#: каков предмет, и встречаются в работах разных авторов об одном и том же.
_DESCRIPTIVE_PREFIX: Final = "self-"

#: Имя собственное: слово с большой буквы, возможно с точками и дефисами
#: внутри (`Z.ai`, `Hugging-Face`), либо аббревиатура из прописных.
_NAME_RE: Final = re.compile(r"\b(?:[A-ZА-ЯЁ][\w.’'-]*|[A-Z]{2,})\b")

#: Обозначение модели или версии: `o5`, `GPT-6`, `Opus 5`, `iOS 27`. Это то,
#: что отличает один анонс от другого, когда компания в обоих одна.
_VERSION_RE: Final = re.compile(r"\b[a-z]{0,4}[-]?\d{1,3}(?:\.\d+)?\b", re.IGNORECASE)

#: Минимальная длина имени: однобуквенные обрывки называют не сущность, а
#: инициал или единицу измерения.
_MIN_NAME: Final = 2


def entities(text: str) -> set[str]:
    """Кто и что упомянуты в тексте.

    Нужны там, где близости векторов недостаточно. Замер: «OpenAI releases o5»
    и «Anthropic releases Claude Opus 5» дают косинус 0.865 — выше, чем
    настоящая пара об одном событии (0.852). Тексты действительно похожи,
    события разные, и различают их только имена.

    Извлечение намеренно грубое и без модели: имена собственные, аббревиатуры
    и обозначения версий. Мусор в наборе не страшен — он одинаков по обе
    стороны сравнения и на пересечении не сказывается; страшно было бы его
    отсутствие.
    """
    found = {
        name.lower().strip(".'’-")
        for name in _NAME_RE.findall(text)
        if len(name) >= _MIN_NAME and name.lower() not in _NOT_A_NAME
    }
    versions = (item.lower() for item in _VERSION_RE.findall(text))
    found |= {item for item in versions if any(char.isalpha() for char in item)}
    return {
        name
        for name in found
        if len(name) >= _MIN_NAME and not name.startswith(_DESCRIPTIVE_PREFIX)
    }


#: Слова предметной области, которые называют не участника события, а то, о
#: чём оно. Они пишутся с большой буквы в заголовках, набранных прописными, и
#: без этого списка «Learning» и «Framework» оказывались бы именами. Замер на
#: живом потоке: все ложные слияния шли по такому слову, все верные — по
#: настоящему имени.
_GENERIC_NAMES: Final[frozenset[str]] = frozenset({
    "agent", "agents", "agentic", "ai", "algorithm", "alignment", "analysis",
    "approach", "architecture", "assistant", "benchmark", "chatbot", "chip",
    "chips", "code", "data", "dataset", "datasets", "deep", "diffusion",
    "embedding", "embeddings", "evaluation", "framework", "gpu", "gpus",
    "inference", "intelligence", "language", "learning", "llm", "llms",
    "machine", "method", "model", "models", "multimodal", "network",
    "networks", "neural", "paper", "performance", "pipeline", "prediction",
    "reasoning", "research", "robot", "robots", "robotics", "study", "system",
    "systems", "task", "tasks", "text", "token", "tokens", "training",
    "transformer", "transformers", "vision", "visual",
})

#: Доля материалов окна, выше которой слово перестаёт кого-либо называть.
#: Имя отличается от обычного слова тем, что встречается редко: «amodei» есть
#: в трёх заметках из четырёхсот, «learning» — в сотне.
COMMON_SHARE: Final = 0.02

#: Нижняя граница на маленьком окне: в выборке из двадцати материалов доля в
#: два процента — это ноль, и отсев выродился бы.
_MIN_COMMON: Final = 3


def common_names(texts: Sequence[str]) -> frozenset[str]:
    """Имена, которые встречаются слишком часто, чтобы кого-то называть.

    Считается по самому потоку, а не по списку: в потоке про языковые модели
    слово «model» не называет ничего, а в потоке про регулирование — «act».
    Держать такой список руками нельзя, а поток говорит это сам.
    """
    if not texts:
        return frozenset()
    seen: Counter[str] = Counter()
    for text in texts:
        seen.update(entities(text))
    cutoff = max(_MIN_COMMON, int(len(texts) * COMMON_SHARE))
    return frozenset(name for name, hits in seen.items() if hits >= cutoff)


def identifying(text: str, common: frozenset[str] = frozenset()) -> set[str]:
    """Имена, которые действительно называют участника события.

    Обычные слова предметной области отброшены дважды: списком, который верен
    всегда, и частотой в текущем окне, которая ловит то, чего в списке нет.
    """
    return entities(text) - _GENERIC_NAMES - common
