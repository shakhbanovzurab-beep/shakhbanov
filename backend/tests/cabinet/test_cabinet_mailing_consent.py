"""Кабинет: согласие на информационные письма — дать, отозвать, доказать.

Обещание документа `/legal/newsletter`: письма идут только по согласию,
отписаться можно ссылкой из письма или тумблером в кабинете, а время
подписки и отписки хранится. Каждое из трёх проверяется здесь.
"""

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.users import digest
from app.features.users.mailing import consent
from app.features.users.mailing.models import ConsentEvent, ConsentSource
from app.models import User, UserSettings
from tests.auth_api.conftest import CREDENTIALS, register
from tests.cabinet.conftest import API, ME
from tests.conftest import as_user


async def _events(session: AsyncSession, user_id: object) -> list[tuple[bool, ConsentSource]]:
    """Журнал согласий читателя по порядку."""
    rows = await session.execute(
        select(ConsentEvent.granted, ConsentEvent.source)
        .where(ConsentEvent.user_id == user_id)
        .order_by(ConsentEvent.created_at),
    )
    return [(granted, source) for granted, source in rows]


async def test_signup_checkbox_is_recorded_in_the_journal(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Галочка формы — это согласие с датой, источником и адресом."""
    await register(client, marketing_consent=True)

    user = await session.scalar(select(User).where(User.email == CREDENTIALS["email"]))
    assert user is not None
    assert consent.state_of(user) is consent.ConsentState.GRANTED
    assert await _events(session, user.id) == [(True, ConsentSource.SIGNUP)]


async def test_no_checkbox_is_no_consent_rather_than_a_refusal(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Не поставить галочку — не то же, что отписаться: в журнале пусто."""
    await register(client)

    user = await session.scalar(select(User).where(User.email == CREDENTIALS["email"]))
    assert user is not None
    assert consent.state_of(user) is consent.ConsentState.NONE
    assert await _events(session, user.id) == []


async def test_new_settings_row_does_not_subscribe_anyone(reader: User) -> None:
    """Строка настроек по умолчанию не включает рассылку.

    Прежде `email_digest` был включён по умолчанию, и аккаунт, заведённый
    мимо формы регистрации, получал письма, на которые не соглашался.
    """
    assert reader.settings is not None
    assert reader.settings.email_digest is False
    assert consent.may_send(reader, reader.settings) is False


async def test_settings_toggle_withdraws_and_grants_consent(
    client: AsyncClient,
    session: AsyncSession,
    reader: User,
) -> None:
    """Тумблер в кабинете — это согласие, и обе его стороны попадают в журнал."""
    headers = as_user(reader)

    on = await client.patch(f"{ME}/settings", json={"email_digest": True}, headers=headers)
    off = await client.patch(f"{ME}/settings", json={"email_digest": False}, headers=headers)

    assert on.status_code == 200
    assert off.status_code == 200
    assert off.json()["email_digest"] is False
    await session.refresh(reader)
    assert consent.state_of(reader) is consent.ConsentState.WITHDRAWN
    assert reader.marketing_withdrawn_at is not None
    assert await _events(session, reader.id) == [
        (True, ConsentSource.SETTINGS),
        (False, ConsentSource.SETTINGS),
    ]


async def test_repeated_consent_keeps_the_original_date(
    session: AsyncSession,
    reader: User,
) -> None:
    """Повторное «да» при действующем согласии ничего не переписывает."""
    consent.grant(session, reader, ConsentSource.SETTINGS, ip="203.0.113.7")
    await session.commit()
    first = reader.marketing_consent_at

    consent.grant(session, reader, ConsentSource.SETTINGS, ip="198.51.100.1")
    await session.commit()

    assert reader.marketing_consent_at == first
    assert reader.consent_ip == "203.0.113.7"
    assert len(await _events(session, reader.id)) == 1


async def test_unsubscribe_link_withdraws_consent(
    client: AsyncClient,
    session: AsyncSession,
    reader: User,
) -> None:
    """Отписка работает без входа: иначе её заменяет кнопка «спам»."""
    consent.grant(session, reader, ConsentSource.SETTINGS, ip=None)
    await session.commit()
    token = digest.unsubscribe_url(reader.id).split("#token=", 1)[1]

    response = await client.post(f"{API}/digest/unsubscribe", json={"token": token})

    assert response.status_code == 204
    await session.refresh(reader)
    assert reader.settings is not None
    await session.refresh(reader.settings)
    assert reader.settings.email_digest is False
    assert consent.state_of(reader) is consent.ConsentState.WITHDRAWN
    assert (await _events(session, reader.id))[-1] == (False, ConsentSource.UNSUBSCRIBE_LINK)


async def test_withdrawal_without_consent_writes_nothing(
    session: AsyncSession,
    reader: User,
) -> None:
    """Кто не соглашался, тот и не отказывался: «отказ» в журнале был бы неправдой."""
    consent.withdraw(session, reader, ConsentSource.UNSUBSCRIBE_LINK, ip=None)
    await session.commit()

    assert consent.state_of(reader) is consent.ConsentState.NONE
    assert await _events(session, reader.id) == []


async def test_settings_row_appears_with_the_consent(session: AsyncSession) -> None:
    """У аккаунта без строки настроек согласие заводит её включённой."""
    user = User(email="bare@shakhbanov.org", display_name="Без настроек", slug="bare")
    session.add(user)
    await session.commit()
    # Так аккаунт приходит в рабочий код: из запроса, со связью уже прочитанной.
    await session.refresh(user, ["settings"])

    consent.grant(session, user, ConsentSource.SETTINGS, ip=None)
    await session.commit()

    prefs = await session.get(UserSettings, user.id)
    assert prefs is not None
    assert prefs.email_digest is True
