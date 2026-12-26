"""Сборка писем и их отправка при регистрации и запросе ссылки."""

from typing import Any

import pytest
from httpx import AsyncClient

from app.core import mail
from app.core.config import settings
from app.features.auth import service as auth_service
from app.features.auth.emails import login_code_letter, welcome_letter
from app.features.auth.service import registration as auth_registration
from app.features.auth.service import signin as auth_signin
from app.shared.enums import Locale

API = "/api/v1/auth"
CREDENTIALS = {
    "email": "reader@example.com",
    "password": "Очень-Надёжный-Пароль-7",
    "display_name": "Читатель",
    "accepted_terms": True,
}


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Перехватывает отправку: тесты не ходят в SMTP."""
    letters: list[dict[str, Any]] = []

    async def _deliver(*, to: str, subject: str, text: str, html: str) -> None:
        letters.append({"to": to, "subject": subject, "text": text, "html": html})

    # Письма входа уходят из трёх модулей сервиса: регистрации, входа и смены
    # пароля, — и каждый связывает `deliver` своим именем.
    for module in (auth_registration, auth_service, auth_signin):
        monkeypatch.setattr(module, "deliver", _deliver)
    return letters


def test_message_carries_both_parts() -> None:
    message = mail.build_message(
        to="reader@example.com",
        subject="Тема",
        text="Текст",
        html="<p>Текст</p>",
    )

    assert message["To"] == "reader@example.com"
    assert message["Subject"] == "Тема"
    assert settings.smtp_from_email in str(message["From"])
    # Текстовая часть обязательна: без неё письмо теряет доверие спам-фильтров.
    assert {part.get_content_type() for part in message.walk()} >= {
        "text/plain",
        "text/html",
    }


async def test_unconfigured_smtp_does_not_raise() -> None:
    """Пока почта не настроена, отправка молча пропускается."""
    assert not mail.is_configured()

    await mail.deliver(to="reader@example.com", subject="Тема", text="Текст", html="<p>x</p>")


def test_letters_are_localised() -> None:
    ru = login_code_letter(Locale.RU, "123456")
    en = login_code_letter(Locale.EN, "123456")

    assert ru.subject != en.subject
    # Русскому читателю письмо приходит по-русски, английскому — по-английски.
    assert "Код" in ru.text
    assert "code" in en.text


def test_login_letter_carries_only_the_code() -> None:
    """Ни кнопки, ни адреса: в письме одна дорога — код.

    Проверка на отсутствие, потому что вернуть ссылку легко и незаметно:
    достаточно передать `compose` адрес вместо `None`.
    """
    letter = login_code_letter(Locale.RU, "123456")

    assert "1 2 3 4 5 6" in letter.html
    assert "/auth/magic" not in letter.html
    assert 'href="http' not in letter.html.split("</p>", 1)[1]


def test_letter_header_names_the_site_by_a_link() -> None:
    """Шапка — знак и адрес ссылкой, а не строкой, которую линкует клиент."""
    letter = login_code_letter(Locale.RU, "123456")
    header = letter.html.split("<h1", 1)[0]

    assert "logo-mail.png" in header
    assert "text-align:center" in header


def test_welcome_letter_greets_by_name() -> None:
    letter = welcome_letter(Locale.RU, "Читатель", "123456")

    assert "Читатель" in letter.html
    assert "Читатель" in letter.text


def test_letter_shows_the_code_in_both_parts() -> None:
    letter = welcome_letter(Locale.RU, "Читатель", "123456")

    # В HTML цифры разрежены для читаемости, в тексте идут подряд.
    assert "1 2 3 4 5 6" in letter.html
    assert "123456" in letter.text


async def test_registration_sends_confirmation_letter(
    client: AsyncClient,
    outbox: list[dict[str, Any]],
) -> None:
    response = await client.post(f"{API}/register", json=CREDENTIALS)

    assert response.status_code == 202
    assert len(outbox) == 1
    assert outbox[0]["to"] == CREDENTIALS["email"]
    # Письмо регистрации ведёт только кодом: ссылки в нём нет.
    assert "/auth/magic" not in outbox[0]["text"]


async def test_login_code_letter_goes_only_to_known_address(
    client: AsyncClient,
    outbox: list[dict[str, Any]],
) -> None:
    await client.post(f"{API}/register", json=CREDENTIALS)
    outbox.clear()

    unknown = await client.post(f"{API}/login-code", json={"email": "nobody@example.com"})
    known = await client.post(f"{API}/login-code", json={"email": CREDENTIALS["email"]})

    # Ответ одинаков, а письмо уходит только настоящему владельцу адреса.
    assert unknown.status_code == known.status_code == 202
    assert [letter["to"] for letter in outbox] == [CREDENTIALS["email"]]


async def test_letter_follows_the_language_of_the_site(
    client: AsyncClient,
    outbox: list[dict[str, Any]],
) -> None:
    """Язык письма берётся с сайта, а не из настроек браузера.

    Заголовок X-Locale ставит сама форма: без него язык угадывался бы по
    Accept-Language, и читатель русской версии с английским браузером получал
    бы письмо не на том языке, на котором регистрировался.
    """
    await client.post(
        f"{API}/register",
        json={**CREDENTIALS, "email": "en@example.com"},
        headers={"X-Locale": "en", "Accept-Language": "ru-RU"},
    )
    await client.post(
        f"{API}/register",
        json={**CREDENTIALS, "email": "ru@example.com"},
        headers={"X-Locale": "ru", "Accept-Language": "en-US"},
    )

    assert outbox[0]["subject"] == "Confirm your email"
    assert outbox[1]["subject"] == "Подтвердите почту"
