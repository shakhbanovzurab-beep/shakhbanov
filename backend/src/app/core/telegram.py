"""Оперативные уведомления владельцу сайта в Telegram.

Почта в этом проекте разговаривает с читателем: код входа, расписка о
вопросе, дайджест. Владельцу она не годится — о регистрации, удалении
аккаунта или очередной волне спама он узнавал либо из логов, либо не узнавал
вовсе, а лог никто не читает в тот момент, когда событие произошло.

Канал устроен как почта в `core/mail.py`, и намеренно: сообщение уходит
фоновой задачей TaskIQ, а при недоступном брокере — прямо из процесса.
Telegram отвечает сотни миллисекунд и иногда не отвечает совсем, и держать на
этом запрос читателя незачем. Отказ доставки не поднимается наверх ни в одной
ветке: уведомление владельцу не стоит того, чтобы из-за него сорвалась
регистрация или потерялся комментарий.

Модуль живёт в `core`, а не в слайсе уведомлений, по двум причинам. Адресат
здесь один — владелец, а слайс `features/notifications` показывает ленту
читателю, и это разные вещи с общим словом в названии. И о злоупотреблении
сообщает `core/ratelimit`: импорт слайса из ядра завернул бы зависимости
кольцом.
"""

import hashlib
import html
import logging
from typing import Final

import httpx

from app.core import cache
from app.core.config import settings
from app.core.jobs import tracked
from app.core.logging import SecretRedactor, get_logger
from app.core.tasks import broker

log = get_logger(__name__)

# Токен живёт в пути запроса — Bot API не принимает его иначе, — а httpx пишет
# полный адрес на уровне INFO. Первая же отправка оставила токен в журнале
# воркера: осторожность самого модуля ничего не стоила, пока за него писала
# библиотека.
#
# Фильтр стоит на логгере httpx, а не на обработчике. Запись чистится до того,
# как её увидит хоть один обработчик, и потому неважно, чей он: у API это
# structlog, у воркера — свой обработчик taskiq, и на нём предыдущая попытка
# как раз и не сработала. Фильтр на обработчике остаётся вторым рубежом — см.
# `core/logging.py`.
logging.getLogger("httpx").addFilter(SecretRedactor())

# Потолок Bot API. Сообщение длиннее отвергается целиком, а не подрезается,
# поэтому режем на своей стороне.
MAX_MESSAGE_CHARS: Final = 4096
# Сколько знаков чужого текста попадает в сообщение. Комментарий бывает на
# две тысячи знаков; владельцу в ленте нужен не он весь, а понимание, идти ли
# смотреть. Полный текст лежит в базе и в админке.
QUOTE_MAX_CHARS: Final = 700
# Префикс счётчиков злоупотреблений в Redis.
_ABUSE_PREFIX: Final = "tg:abuse:"


def is_configured() -> bool:
    """Канал настроен, когда известны и бот, и чат: одного мало."""
    return settings.telegram_bot_token is not None and bool(settings.telegram_chat_id)


def quote(value: str, limit: int = QUOTE_MAX_CHARS) -> str:
    """Готовит чужой текст к вставке в сообщение.

    Сообщения уходят с `parse_mode=HTML`, то есть имя вида `<b>Вася` сломало
    бы разметку всего сообщения, а `<a href=…>` превратил бы уведомление в
    чужую ссылку. Экранирование здесь обязательно, а не косметика.
    """
    text = " ".join(value.split())
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return html.escape(text)


async def send_now(text: str) -> None:
    """Отправляет сообщение синхронно по отношению к вызывающему коду."""
    token = settings.telegram_bot_token
    chat_id = settings.telegram_chat_id
    if token is None or not chat_id:
        log.warning("telegram_not_configured")
        return

    # Токен входит в путь запроса, поэтому адрес не попадает ни в лог, ни в
    # сообщение об ошибке: журнал приложения читают больше людей, чем `.env`.
    url = f"{settings.telegram_api_base_url}/bot{token.get_secret_value()}/sendMessage"
    payload: dict[str, object] = {
        "chat_id": chat_id,
        "text": text[:MAX_MESSAGE_CHARS],
        "parse_mode": "HTML",
        # Ссылка на материал разворачивалась бы превью на пол-экрана, и лента
        # из десяти комментариев переставала бы читаться.
        "link_preview_options": {"is_disabled": True},
    }
    try:
        response = await _shared_client().post(url, json=payload)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        # Ответ Bot API объясняет отказ по делу: «chat not found», «bot was
        # blocked». Без него настройка чата отлаживается вслепую.
        log.warning(
            "telegram_send_rejected",
            status=exc.response.status_code,
            detail=exc.response.text[:200],
        )
        return
    except httpx.HTTPError as exc:
        log.warning("telegram_send_failed", error=type(exc).__name__)
        return
    log.info("telegram_sent")


@broker.task(task_name="telegram.send")
@tracked("telegram.send")
async def send_task(text: str) -> None:
    """Фоновая задача воркера: доставляет одно сообщение."""
    await send_now(text)


async def deliver(text: str) -> None:
    """Ставит сообщение в очередь; при недоступном брокере шлёт напрямую."""
    if not is_configured():
        return

    try:
        await send_task.kiq(text)
    except Exception as exc:  # noqa: BLE001 — брокер не должен ронять запрос
        log.warning("telegram_enqueue_failed", error=type(exc).__name__)
        await send_now(text)


# --- Злоупотребления ---
#
# Сообщения о действиях читателей — регистрация, комментарий, платёж —
# собирает `core/telegram_events.py`; здесь остаётся то, что сообщает о
# потоке отказов, а не о человеке.


async def report_abuse(kind: str, *, identity: str, detail: str) -> None:
    """Сообщает о попытке злоупотребления — но не о каждом отдельном отказе.

    Отказ лимита или отклонённый гардрейлом комментарий — обычное дело, и
    сообщение на каждый из них превратило бы канал в поток, который перестают
    читать: сканер портов набирает сотни отказов в минуту, и ровно в этот
    момент важное сообщение утонет.

    Поэтому считается серия. Уведомление уходит один раз — когда источник
    набрал `telegram_abuse_threshold` отказов внутри окна; дальше в этом окне
    он молчит, а после истечения окна счёт начинается заново. Так владелец
    видит начало каждой волны и не видит её продолжения.
    """
    if not is_configured():
        return

    hits = await _count_abuse(kind, identity)
    if hits != settings.telegram_abuse_threshold:
        return

    # Источник целиком остаётся в журнале на сервере в РФ; в Telegram уходит
    # только отпечаток, по которому эту строку и находят.
    log.warning("abuse_reported", kind=kind, identity=identity, fingerprint=fingerprint(identity))
    minutes = settings.telegram_abuse_window_seconds // 60
    await deliver(
        message(
            "🚨",
            "Похоже на злоупотребление",
            [
                ("Что", quote(_ABUSE_TITLES.get(kind, kind))),
                ("Источник", f"<code>{fingerprint(identity)}</code>"),
                ("Отказов", f"{hits} за {minutes} мин."),
            ],
            tag="#абьюз",
            footer=quote(detail),
        ),
    )


# Человеческие названия для видов злоупотребления. Владельцу в телефон
# приходит не `rate_limit`, а то, что произошло.
_ABUSE_TITLES: Final[dict[str, str]] = {
    "rate_limit": "превышение частоты обращений",
    "moderation": "комментарии не проходят модерацию",
    "credentials": "подбор пароля",
    "captcha": "проверка «я не робот» не проходится",
}


def fingerprint(identity: str) -> str:
    """Короткий отпечаток источника вместо самого источника.

    Источник — адрес почты, IP или идентификатор, то есть персональные
    данные, и в Telegram он не уходит. Отпечаток тот же, что пишет журнал
    приложения (`abuse_reported`), — по нему владелец находит строку в
    журналах на сервере.
    """
    return hashlib.sha256(identity.encode()).hexdigest()[:12]


async def _count_abuse(kind: str, identity: str) -> int:
    """Сколько отказов набрал источник внутри текущего окна.

    Срок жизни ставится только на первом отказе: `EXPIRE` на каждом продлевал
    бы окно бесконечно, и поток, идущий без пауз, не пересёк бы границу
    никогда.

    Недоступный Redis отвечает нулём, то есть уведомление не уходит. Это
    осознанный выбор в пользу тишины: без счётчика единственная альтернатива —
    слать сообщение на каждый отказ, а это и есть тот самый поток.
    """
    key = f"{_ABUSE_PREFIX}{kind}:{identity}"
    try:
        redis = cache.client()
        hits = int(await redis.incr(key))
        if hits == 1:
            await redis.expire(key, settings.telegram_abuse_window_seconds)
    except Exception as exc:  # noqa: BLE001 — кэш не должен ронять запрос
        log.warning("telegram_abuse_count_failed", error=type(exc).__name__)
        return 0
    return hits


def message(
    mark: str,
    title: str,
    fields: list[tuple[str, str]],
    *,
    tag: str,
    footer: str = "",
) -> str:
    """Собирает сообщение единого вида: заголовок, поля, текст, тег.

    Тег — не украшение: поиск по чату в Telegram работает по словам, и
    `#комментарий` отделяет одно событие от остальных без чтения всей ленты.
    """
    lines = [f"{mark} <b>{html.escape(title)}</b>", ""]
    lines += [f"<b>{html.escape(name)}:</b> {value}" for name, value in fields]
    if footer:
        lines += ["", footer]
    lines += ["", tag]
    return "\n".join(lines)


_client_singleton: httpx.AsyncClient | None = None


def _shared_client() -> httpx.AsyncClient:
    """Общий клиент канала: соединение живёт между сообщениями.

    Уведомления идут пачками — волна регистраций, поток комментариев под
    свежим материалом, — и полное рукопожатие TLS на каждое из них платилось
    бы из времени ответа читателю там, где брокер недоступен. Рядом так же
    устроены проверка Turnstile и гардрейл контента.
    """
    global _client_singleton  # noqa: PLW0603 — один клиент на процесс
    if _client_singleton is None or _client_singleton.is_closed:
        _client_singleton = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.telegram_timeout_seconds, connect=3.0),
        )
    return _client_singleton


async def close_client() -> None:
    """Закрывает общий клиент при остановке приложения."""
    global _client_singleton  # noqa: PLW0603 — освобождаем общий клиент
    if _client_singleton is not None:
        await _client_singleton.aclose()
        _client_singleton = None
