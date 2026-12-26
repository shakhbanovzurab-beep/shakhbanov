"""Отправка писем через SMTP.

Транспорт вынесен в core: письмами пользуются несколько слайсов (вход по
ссылке, подтверждение адреса, рассылка), а текст письма остаётся в слайсе.

Отправка идёт фоновой задачей TaskIQ: SMTP-сервер отвечает сотни миллисекунд,
и держать на этом HTTP-запрос читателя незачем. Если брокер недоступен,
письмо уходит прямо из процесса — это медленнее, но лучше, чем молча пропасть.
"""

from email.headerregistry import Address
from email.message import EmailMessage
from typing import Final

import aiosmtplib

from app.core.config import settings
from app.core.jobs import tracked
from app.core.logging import get_logger
from app.core.tasks import broker

log = get_logger(__name__)

# Порт implicit TLS: соединение шифруется с первого байта. На 587 применяется
# STARTTLS, на 25 — открытый канал; выбор делает номер порта, а не флаг.
_IMPLICIT_TLS_PORT: Final = 465


def is_configured() -> bool:
    """Почта настроена, когда известен хост: без него отправлять некуда."""
    return bool(settings.smtp_host)


def build_message(*, to: str, subject: str, text: str, html: str) -> EmailMessage:
    """Собирает письмо с текстовой и HTML-частями.

    Текстовая часть обязательна: без неё письмо теряет баллы у спам-фильтров и
    не читается в клиентах с отключённым HTML.
    """
    message = EmailMessage()
    local, _, domain = settings.smtp_from_email.partition("@")
    message["From"] = Address(settings.smtp_from_name, local, domain)
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    message.add_alternative(html, subtype="html")
    return message


async def send_now(*, to: str, subject: str, text: str, html: str) -> None:
    """Отправляет письмо синхронно по отношению к вызывающему коду."""
    if not is_configured():
        log.warning("smtp_not_configured", subject=subject)
        return

    password = settings.smtp_password
    await aiosmtplib.send(
        build_message(to=to, subject=subject, text=text, html=html),
        hostname=settings.smtp_host,
        port=settings.smtp_port,
        username=settings.smtp_user,
        password=password.get_secret_value() if password else None,
        use_tls=settings.smtp_port == _IMPLICIT_TLS_PORT,
        start_tls=settings.smtp_port != _IMPLICIT_TLS_PORT,
        timeout=settings.smtp_timeout_seconds,
    )
    log.info("email_sent", subject=subject)


@broker.task(task_name="mail.send")
@tracked("mail.send")
async def send_email_task(to: str, subject: str, text: str, html: str) -> None:
    """Фоновая задача воркера: доставляет одно письмо."""
    await send_now(to=to, subject=subject, text=text, html=html)


async def deliver(*, to: str, subject: str, text: str, html: str) -> None:
    """Ставит письмо в очередь; при недоступном брокере шлёт напрямую."""
    if not is_configured():
        log.warning("smtp_not_configured", subject=subject)
        return

    try:
        await send_email_task.kiq(to=to, subject=subject, text=text, html=html)
    except Exception as exc:  # noqa: BLE001 — брокер не должен ронять вход
        log.warning("mail_enqueue_failed", error=type(exc).__name__)
        await send_now(to=to, subject=subject, text=text, html=html)
