"""Форма «Есть вопрос»: приём обращения, письма и отказы."""

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.feedback.emails import owner_letter, receipt_letter
from app.features.feedback.models import FeedbackMessage
from app.features.feedback.schemas import MAX_FEEDBACK_CHARS
from app.features.feedback.service import FeedbackService, FeedbackTooLongError
from app.shared.context import RequestContext
from app.shared.enums import DeviceType, Locale
from tests.conftest import OUTBOX

API = "/api/v1/feedback/questions"

QUESTION = {
    "name": "Читатель",
    "email": "Reader@Example.COM",
    "body": "Как вы считаете счётчик просмотров?",
    "accepted_privacy": True,
}


# --- Эндпоинт ---


async def test_question_is_accepted_and_stored(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    response = await client.post(API, json=QUESTION)

    assert response.status_code == 202
    assert response.json() == {"status": "accepted"}
    stored = await session.scalar(select(FeedbackMessage))
    assert stored is not None
    # Адрес нормализуется: иначе один и тот же человек попадал бы в таблицу
    # дважды и его запрос «покажите мои данные» находил бы половину.
    assert stored.email == "reader@example.com"
    assert stored.body == QUESTION["body"]


async def test_stored_question_carries_the_consent_proof(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Закон требует показать не только факт согласия, но и его текст."""
    await client.post(API, json=QUESTION)

    stored = await session.scalar(select(FeedbackMessage))
    assert stored is not None
    assert stored.consented_at is not None
    assert stored.policy_revision == settings.privacy_policy_revision


async def test_question_reaches_the_owner_and_returns_a_receipt(client: AsyncClient) -> None:
    await client.post(API, json=QUESTION)

    recipients = [letter["to"] for letter in OUTBOX]
    assert (settings.feedback_to_email or settings.smtp_from_email) in recipients
    assert "reader@example.com" in recipients
    # Расписка возвращает отправителю его же текст: форма черновиков не хранит.
    receipt = next(letter for letter in OUTBOX if letter["to"] == "reader@example.com")
    assert QUESTION["body"] in receipt["text"]


async def test_unchecked_consent_is_refused(client: AsyncClient, session: AsyncSession) -> None:
    """Снятая галочка согласием не является — отказ приходит валидацией."""
    response = await client.post(API, json={**QUESTION, "accepted_privacy": False})

    assert response.status_code == 422
    assert await session.scalar(select(func.count()).select_from(FeedbackMessage)) == 0


async def test_missing_consent_field_is_refused(client: AsyncClient) -> None:
    payload = {key: value for key, value in QUESTION.items() if key != "accepted_privacy"}

    assert (await client.post(API, json=payload)).status_code == 422


async def test_broken_address_is_refused(client: AsyncClient) -> None:
    assert (await client.post(API, json={**QUESTION, "email": "не-адрес"})).status_code == 422


async def test_oversized_body_never_reaches_normalisation(client: AsyncClient) -> None:
    """Потолок сырого ввода стоит до сервиса: мегабайт чужого текста не нормализуется."""
    payload = {**QUESTION, "body": "я" * (MAX_FEEDBACK_CHARS * 4 + 1)}

    assert (await client.post(API, json=payload)).status_code == 422


# --- Сервис ---


def _context() -> RequestContext:
    """Обстоятельства запроса, каких хватает сервису обращений."""
    return RequestContext(
        locale=Locale.RU,
        device_type=DeviceType.DESKTOP,
        os_family=None,
        browser_family=None,
        country=None,
        region=None,
        referrer_host=None,
        utm_source=None,
        anonymous_id=None,
        session_id="",
        ip_address="203.0.113.7",
        user_agent=None,
    )


async def test_service_refuses_a_body_long_after_normalisation(session: AsyncSession) -> None:
    """Видимая длина считается по нормализованному тексту, а не по сырому."""
    with pytest.raises(FeedbackTooLongError):
        await FeedbackService(session).submit(
            name="Читатель",
            email="reader@example.com",
            body="я" * (MAX_FEEDBACK_CHARS + 1),
            ctx=_context(),
        )


async def test_service_refuses_a_body_that_normalises_to_nothing(session: AsyncSession) -> None:
    with pytest.raises(FeedbackTooLongError):
        await FeedbackService(session).submit(
            name="Читатель",
            email="reader@example.com",
            # Символы нулевой ширины: видимого текста в строке нет вовсе.
            body="\u200b\u200b\u200b",
            ctx=_context(),
        )


# --- Письма ---


def test_owner_letter_escapes_the_readers_text() -> None:
    """Вопрос пишет посторонний: его разметка не должна стать разметкой письма."""
    letter = owner_letter(
        name="Читатель",
        email="reader@example.com",
        body='<img src=x onerror="alert(1)">',
        locale=Locale.RU,
    )

    # Проверяем начинку, а не всё письмо: в шапке письма стоит свой <img> —
    # знак сайта, и он к присланному тексту отношения не имеет.
    body = letter.html.split("</h1>", 1)[1]
    assert "<img" not in body
    assert "&lt;img" in body


def test_receipt_is_localised() -> None:
    assert receipt_letter(Locale.EN, name="Reader", body="q").subject == "Your question has arrived"
    assert receipt_letter(Locale.RU, name="Читатель", body="в").subject == "Вопрос получен"
