"""Кабинет: еженедельный дайджест — час читателя и выпуск без дублей."""

from datetime import UTC, datetime, timedelta

import aiosmtplib
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.users import digest
from app.features.users.mailing import consent, sender
from app.features.users.mailing.models import ConsentSource, DigestDelivery, DigestStatus
from app.features.users.mailing.planner import plan
from app.features.users.mailing.schedule import due_slot
from app.models import User
from tests.conftest import OUTBOX, make_post


def _due(
    now: datetime,
    *,
    weekday: int = 1,
    hour: int = 9,
    timezone: str = "Europe/Moscow",
    last_sent: datetime | None = None,
) -> tuple[datetime, str] | None:
    """Расписание читателя по умолчанию: вторник, 09:00, Москва."""
    return due_slot(
        weekday=weekday,
        hour=hour,
        timezone=timezone,
        last_sent=last_sent,
        now=now,
    )


async def _subscribe(session: AsyncSession, user: User) -> None:
    """Согласие дано, час читателя — сейчас по UTC."""
    consent.grant(session, user, ConsentSource.SETTINGS, ip=None)
    assert user.settings is not None
    now = datetime.now(UTC)
    user.settings.digest_weekday = now.weekday()
    user.settings.digest_hour = now.hour
    user.settings.timezone = "UTC"
    await session.commit()
    OUTBOX.clear()


async def _deliveries(session: AsyncSession, user: User) -> list[DigestDelivery]:
    """Журнал выпусков читателя."""
    rows = await session.scalars(
        select(DigestDelivery)
        .where(DigestDelivery.user_id == user.id)
        .execution_options(populate_existing=True),
    )
    return list(rows.all())


def test_digest_is_due_at_the_readers_own_hour() -> None:
    """«Утро вторника» у московского и калифорнийского читателя — разные моменты."""
    # Вторник, 09:00 в Москве — это 06:00 UTC.
    moment = datetime(2026, 9, 8, 6, 0, tzinfo=UTC)

    assert _due(moment) == (moment, "2026-W37")
    assert _due(moment - timedelta(minutes=15)) is None
    assert _due(moment, timezone="America/Los_Angeles") is None


def test_missed_run_is_caught_up_but_not_into_the_night() -> None:
    """Перезапуск воркера в назначенный час не стоит читателю письма."""
    moment = datetime(2026, 9, 8, 6, 0, tzinfo=UTC)

    assert _due(moment + timedelta(hours=2)) is not None
    assert _due(moment + timedelta(hours=7)) is None


def test_half_hour_zones_are_served() -> None:
    """09:00 в Индии — 03:30 UTC: совпасть с запуском в начале часа ему нечем."""
    moment = datetime(2026, 9, 8, 3, 30, tzinfo=UTC)

    assert _due(moment, timezone="Asia/Kolkata") == (moment, "2026-W37")


def test_hour_skipped_by_daylight_saving_still_gets_a_letter() -> None:
    """В ночь перевода часов 02:00 в Берлине не наступает, а письмо — да."""
    # Воскресенье 29.03.2026: в 02:00 часы переводят на 03:00 (01:00 UTC).
    moment = datetime(2026, 3, 29, 1, 0, tzinfo=UTC)

    due = _due(moment, weekday=6, hour=2, timezone="Europe/Berlin")

    assert due is not None
    assert due[0] == moment


def test_digest_is_not_repeated_within_six_days() -> None:
    """Смена дня с воскресенья на понедельник не даёт двух писем за два дня."""
    monday = datetime(2026, 9, 7, 6, 0, tzinfo=UTC)
    sunday_letter = monday - timedelta(days=1)

    assert _due(monday, weekday=0, last_sent=sunday_letter) is None
    assert _due(monday, weekday=0, last_sent=monday - timedelta(days=7)) is not None


def test_vanished_timezone_falls_back_to_utc() -> None:
    """Исчезнувший пояс не должен ронять рассылку целиком."""
    moment = datetime(2026, 9, 8, 9, 0, tzinfo=UTC)

    assert _due(moment, timezone="Mars/Olympus") == (moment, "2026-W37")


async def test_no_letter_without_consent(session: AsyncSession, author: User, reader: User) -> None:
    """Включённый тумблер без согласия — прежнее значение по умолчанию — не пишет."""
    await make_post(session, author, slug="no-consent", title_ru="Свежий материал")
    await _subscribe(session, reader)
    reader.marketing_consent_at = None
    await session.commit()

    report = await digest.run(session)

    assert report.sent == 0
    assert OUTBOX == []
    assert await _deliveries(session, reader) == []


async def test_digest_goes_out_once(session: AsyncSession, author: User, reader: User) -> None:
    """Есть о чём писать — письмо уходит, второй запуск его не повторяет."""
    await make_post(session, author, slug="fresh", title_ru="Свежий материал")
    await _subscribe(session, reader)

    first = await digest.run(session)
    second = await digest.run(session)

    assert (first.sent, second.sent) == (1, 0)
    assert len(OUTBOX) == 1
    assert OUTBOX[0]["to"] == reader.email
    assert "Свежий материал" in OUTBOX[0]["text"]
    [delivery] = await _deliveries(session, reader)
    assert delivery.status is DigestStatus.SENT
    assert delivery.entries == 1
    assert delivery.sent_at is not None


async def test_planning_twice_makes_one_issue(session: AsyncSession, reader: User) -> None:
    """Два планировщика в один час договариваются в базе, а не в ящике читателя."""
    await _subscribe(session, reader)
    now = datetime.now(UTC)

    assert await plan(session, now) == 1
    assert await plan(session, now) == 0


async def test_empty_digest_is_skipped_and_logged(session: AsyncSession, reader: User) -> None:
    """Письмо «за неделю ничего не вышло» — причина нажать «спам»."""
    await _subscribe(session, reader)

    report = await digest.run(session)

    assert report.sent == 0
    assert OUTBOX == []
    [delivery] = await _deliveries(session, reader)
    assert (delivery.status, delivery.last_error) == (DigestStatus.SKIPPED, "empty")


async def test_unsubscribe_after_planning_stops_the_letter(
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Отписка между планированием и отправкой успевает: письмо не уходит."""
    await make_post(session, author, slug="late-unsub", title_ru="Свежий материал")
    await _subscribe(session, reader)
    await plan(session, datetime.now(UTC))
    consent.withdraw(session, reader, ConsentSource.UNSUBSCRIBE_LINK, ip=None)
    await session.commit()

    report = await sender.drain(session)

    assert report.skipped == 1
    assert OUTBOX == []
    [delivery] = await _deliveries(session, reader)
    assert delivery.last_error == "consent_withdrawn"


@pytest.mark.parametrize(
    ("error", "status", "detail"),
    [
        (aiosmtplib.SMTPConnectError("down"), DigestStatus.PENDING, "smtp_connect"),
        (aiosmtplib.SMTPDataError(451, "later"), DigestStatus.PENDING, "smtp_451"),
        (aiosmtplib.SMTPDataError(550, "no"), DigestStatus.FAILED, "smtp_550"),
        (
            aiosmtplib.SMTPServerDisconnected("gone"),
            DigestStatus.FAILED,
            "unknown_outcome_SMTPServerDisconnected",
        ),
    ],
)
async def test_smtp_failures_are_retried_only_when_nothing_was_sent(
    session: AsyncSession,
    author: User,
    reader: User,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    status: DigestStatus,
    detail: str,
) -> None:
    """Повтор — только когда письмо заведомо не принято; иначе второе письмо хуже."""
    await make_post(session, author, slug="smtp-fails", title_ru="Свежий материал")
    await _subscribe(session, reader)

    async def _fail(**_: str) -> None:
        raise error

    monkeypatch.setattr(sender, "send_now", _fail)
    await digest.run(session)

    [delivery] = await _deliveries(session, reader)
    assert (delivery.status, delivery.last_error) == (status, detail)
    if status is DigestStatus.PENDING:
        assert delivery.next_attempt_at > datetime.now(UTC)
        assert delivery.attempts == 1


async def test_retry_goes_out_when_its_time_comes(
    session: AsyncSession,
    author: User,
    reader: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Временный отказ почты стоит читателю задержки, а не письма."""
    await make_post(session, author, slug="smtp-retry", title_ru="Свежий материал")
    await _subscribe(session, reader)
    calls: list[str] = []

    async def _flaky(*, to: str, subject: str, text: str, html: str) -> None:
        calls.append(to)
        if len(calls) == 1:
            raise aiosmtplib.SMTPConnectError("down")
        OUTBOX.append({"to": to, "subject": subject, "text": text, "html": html})

    monkeypatch.setattr(sender, "send_now", _flaky)
    await digest.run(session)
    await session.execute(update(DigestDelivery).values(next_attempt_at=datetime.now(UTC)))
    await session.commit()

    report = await sender.drain(session)

    assert report.sent == 1
    assert len(OUTBOX) == 1


async def test_interrupted_delivery_is_closed_not_resent(
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Воркер упал посреди отправки: письмо могло уйти, и повтор хуже потери."""
    await make_post(session, author, slug="crashed", title_ru="Свежий материал")
    await _subscribe(session, reader)
    await plan(session, datetime.now(UTC))
    await sender.claim(session, datetime.now(UTC))
    await session.execute(
        update(DigestDelivery).values(next_attempt_at=datetime.now(UTC) - timedelta(minutes=1)),
    )
    await session.commit()

    report = await sender.drain(session)

    assert report.interrupted == 1
    assert OUTBOX == []
    [delivery] = await _deliveries(session, reader)
    assert (delivery.status, delivery.last_error) == (DigestStatus.FAILED, "interrupted")


async def test_one_broken_address_does_not_stop_the_rest(
    session: AsyncSession,
    author: User,
    reader: User,
    stranger: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Отказ одного адреса не оставляет без письма остальных."""
    await make_post(session, author, slug="partial", title_ru="Свежий материал")
    await _subscribe(session, reader)
    await _subscribe(session, stranger)

    async def _picky(*, to: str, subject: str, text: str, html: str) -> None:
        if to == reader.email:
            raise aiosmtplib.SMTPRecipientsRefused([])
        OUTBOX.append({"to": to, "subject": subject, "text": text, "html": html})

    monkeypatch.setattr(sender, "send_now", _picky)
    report = await digest.run(session)

    assert (report.sent, report.failed) == (1, 1)
    assert [letter["to"] for letter in OUTBOX] == [stranger.email]


async def _two_posts(session: AsyncSession, author: User, reader: User, slug: str) -> None:
    """Свежий материал без раздела и материал постарше из любимого раздела."""
    from app.features.events.models import UserProfileFeature  # noqa: PLC0415
    from app.models import Category  # noqa: PLC0415

    loved = Category(slug=slug, name_ru="Статистика", name_en="Statistics")
    session.add(loved)
    await session.commit()
    await make_post(session, author, slug=f"{slug}-fresh", title_ru="Свежий и чужой")
    await make_post(
        session,
        author,
        slug=f"{slug}-older",
        title_ru="Постарше, но свой",
        category=loved,
        published_at=datetime.now(UTC) - timedelta(days=2),
    )
    session.add(UserProfileFeature(user_id=reader.id, category_affinity={slug: 1.0}))
    await _subscribe(session, reader)


async def test_digest_is_ordered_by_reading_history(
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Письмо открывается тем, что ближе читателю, а не просто самым свежим.

    За неделю выходит несколько материалов, а читают из письма один-два —
    какие именно, решает первая позиция.
    """
    await _two_posts(session, author, reader, "stats")

    assert (await digest.run(session)).sent == 1

    body = OUTBOX[0]["text"]
    assert body.index("Постарше, но свой") < body.index("Свежий и чужой")


async def test_digest_ignores_history_when_personalisation_is_off(
    session: AsyncSession,
    author: User,
    reader: User,
) -> None:
    """Выключенная персональная лента выключает её и в письме."""
    await _two_posts(session, author, reader, "stats-off")
    assert reader.settings is not None
    reader.settings.personalized_feed = False
    await session.commit()

    assert (await digest.run(session)).sent == 1

    body = OUTBOX[0]["text"]
    assert body.index("Свежий и чужой") < body.index("Постарше, но свой")
