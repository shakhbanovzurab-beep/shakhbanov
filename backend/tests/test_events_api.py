"""Приём поведенческих событий и свёртка признаков."""

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events_bus import EventBus
from app.features.events.schemas import EventIn
from app.features.events.service import EventService
from app.models import BehaviorEvent, PostStats, User, UserPostInteraction
from app.shared.context import build_request_context
from app.shared.enums import DeviceType, EventType
from tests.conftest import as_guest, make_post
from tests.test_request_context import make_request

API = "/api/v1/events"
IPHONE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile"
GOOGLEBOT_UA = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


async def test_guest_event_is_accepted(client: AsyncClient, session: AsyncSession) -> None:
    response = await client.post(f"{API}/", json={"event_type": "post_view"})

    assert response.status_code == 202
    assert response.json()["accepted"] == 1
    assert await session.scalar(select(func.count()).select_from(BehaviorEvent)) == 1


async def test_guest_receives_anonymous_id(client: AsyncClient) -> None:
    response = await client.post(f"{API}/", json={"event_type": "post_view"})

    anonymous_id = response.json()["anonymous_id"]
    assert anonymous_id
    assert any("shk_aid=" in c for c in response.headers.get_list("set-cookie"))


async def test_existing_anonymous_id_is_reused(client: AsyncClient) -> None:
    """Идентификатор берётся из cookie, а не из заголовка."""
    response = await client.post(
        f"{API}/",
        json={"event_type": "post_view"},
        headers=as_guest("guest-42"),
    )

    assert response.json()["anonymous_id"] == "guest-42"
    assert not any("shk_aid=" in c for c in response.headers.get_list("set-cookie"))


async def test_anonymous_id_header_is_ignored(client: AsyncClient) -> None:
    """Заголовок больше не назначает личность гостя.

    Идентификатор гостя — ключ владения диалогом с агентом. Пока его можно
    было назвать заголовком, владение сводилось к тому, что обратившийся
    произнёс чужой идентификатор.
    """
    response = await client.post(
        f"{API}/",
        json={"event_type": "post_view"},
        headers={"X-Anonymous-Id": "someone-else"},
    )

    assert response.json()["anonymous_id"] != "someone-else"


async def test_server_records_device_and_locale(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    await client.post(
        f"{API}/",
        json={"event_type": "post_view"},
        headers={"User-Agent": IPHONE_UA, "X-Locale": "en", "CF-IPCountry": "kz"},
    )

    event = await session.scalar(select(BehaviorEvent))
    assert event is not None
    assert event.device_type == DeviceType.MOBILE
    assert event.locale == "en"
    assert event.country == "KZ"


async def test_client_cannot_forge_context(client: AsyncClient, session: AsyncSession) -> None:
    """Страну и устройство ставит сервер, а не полезная нагрузка клиента."""
    await client.post(
        f"{API}/",
        json={"event_type": "post_view", "payload": {"country": "US", "device_type": "desktop"}},
        headers={"CF-IPCountry": "ru"},
    )

    event = await session.scalar(select(BehaviorEvent))
    assert event is not None
    assert event.country == "RU"


async def test_batch_is_accepted(client: AsyncClient, session: AsyncSession) -> None:
    events = [{"event_type": "post_impression"} for _ in range(5)]

    response = await client.post(f"{API}/batch", json={"events": events})

    assert response.json()["accepted"] == 5
    assert await session.scalar(select(func.count()).select_from(BehaviorEvent)) == 5


async def test_oversized_batch_is_rejected(client: AsyncClient) -> None:
    events = [{"event_type": "post_view"} for _ in range(51)]

    assert (await client.post(f"{API}/batch", json={"events": events})).status_code == 422


async def test_empty_batch_is_rejected(client: AsyncClient) -> None:
    assert (await client.post(f"{API}/batch", json={"events": []})).status_code == 422


async def test_unknown_event_type_is_rejected(client: AsyncClient) -> None:
    response = await client.post(f"{API}/", json={"event_type": "выдуманное_событие"})

    assert response.status_code == 422


async def test_scroll_depth_is_range_checked(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/",
        json={"event_type": "post_scroll", "scroll_depth": 1.5},
    )

    assert response.status_code == 422


async def test_interaction_is_built_for_authenticated_user(
    session: AsyncSession,
    author: User,
    stub_bus: EventBus,
) -> None:
    post = await make_post(session, author, slug="tracked", title_ru="Отслеживаемый")
    service = EventService(session, stub_bus)


    ctx = build_request_context(make_request({"user-agent": IPHONE_UA}))
    await service.ingest(
        [
            EventIn(event_type=EventType.POST_VIEW, post_id=post.id),
            EventIn(event_type=EventType.POST_SCROLL, post_id=post.id, scroll_depth=0.8,
                    dwell_seconds=240),
            EventIn(event_type=EventType.POST_FAVORITE, post_id=post.id),
            EventIn(event_type=EventType.NOTE_CREATED, post_id=post.id),
        ],
        ctx,
        author.id,
    )

    row = await session.get(UserPostInteraction, (author.id, post.id))
    assert row is not None
    assert row.views == 1
    assert row.max_scroll_depth == 0.8
    assert row.total_dwell_seconds == 240
    assert row.is_favorite
    assert row.notes_count == 1
    assert row.engagement_score > 0


async def test_interaction_scroll_depth_only_grows(
    session: AsyncSession,
    author: User,
    stub_bus: EventBus,
) -> None:
    post = await make_post(session, author, slug="scrolled", title_ru="Прокрученный")
    service = EventService(session, stub_bus)


    ctx = build_request_context(make_request({}))
    await service.ingest(
        [EventIn(event_type=EventType.POST_SCROLL, post_id=post.id, scroll_depth=0.9)],
        ctx,
        author.id,
    )
    await service.ingest(
        [EventIn(event_type=EventType.POST_SCROLL, post_id=post.id, scroll_depth=0.2)],
        ctx,
        author.id,
    )

    row = await session.get(UserPostInteraction, (author.id, post.id))
    assert row is not None
    assert row.max_scroll_depth == 0.9


async def test_unfavorite_reverses_favorite(
    session: AsyncSession,
    author: User,
    stub_bus: EventBus,
) -> None:
    post = await make_post(session, author, slug="toggled", title_ru="Переключаемый")
    service = EventService(session, stub_bus)


    ctx = build_request_context(make_request({}))
    await service.ingest(
        [
            EventIn(event_type=EventType.POST_FAVORITE, post_id=post.id),
            EventIn(event_type=EventType.POST_UNFAVORITE, post_id=post.id),
        ],
        ctx,
        author.id,
    )

    row = await session.get(UserPostInteraction, (author.id, post.id))
    assert row is not None
    assert not row.is_favorite


async def test_reaction_emoji_is_stored(
    session: AsyncSession,
    author: User,
    stub_bus: EventBus,
) -> None:
    post = await make_post(session, author, slug="reacted", title_ru="С реакцией")
    service = EventService(session, stub_bus)


    ctx = build_request_context(make_request({}))
    await service.ingest(
        [EventIn(event_type=EventType.POST_REACTION, post_id=post.id, payload={"emoji": "🔥"})],
        ctx,
        author.id,
    )

    row = await session.get(UserPostInteraction, (author.id, post.id))
    assert row is not None
    assert row.reaction_emoji == "🔥"


async def test_view_increments_public_counters(
    session: AsyncSession,
    author: User,
    stub_bus: EventBus,
) -> None:
    """Просмотр гостя виден в карточке материала."""
    post = await make_post(session, author, slug="counted", title_ru="Считаемый", views=0)
    service = EventService(session, stub_bus)
    ctx = build_request_context(make_request({"x-anonymous-id": "guest-1"}))

    await service.ingest([EventIn(event_type=EventType.POST_VIEW, post_id=post.id)], ctx, None)

    stats = await session.get(PostStats, post.id)
    assert stats is not None
    await session.refresh(stats)
    assert stats.views == 1
    assert stats.unique_readers == 1


async def test_repeat_view_does_not_add_unique_reader(
    session: AsyncSession,
    author: User,
    stub_bus: EventBus,
) -> None:
    """Возврат того же читателя увеличивает просмотры, но не уникальных."""
    post = await make_post(session, author, slug="revisited", title_ru="Перечитанный", views=0)
    service = EventService(session, stub_bus)
    ctx = build_request_context(make_request({"cookie": "shk_aid=guest-2"}))

    for _ in range(3):
        await service.ingest([EventIn(event_type=EventType.POST_VIEW, post_id=post.id)], ctx, None)

    stats = await session.get(PostStats, post.id)
    assert stats is not None
    await session.refresh(stats)
    assert stats.views == 3
    assert stats.unique_readers == 1


async def test_bot_traffic_is_not_counted(
    session: AsyncSession,
    author: User,
    stub_bus: EventBus,
) -> None:
    """Краулер попадает в сырые события, но не в публичные счётчики."""
    post = await make_post(session, author, slug="crawled", title_ru="Обойдённый", views=0)
    service = EventService(session, stub_bus)
    ctx = build_request_context(make_request({"user-agent": GOOGLEBOT_UA}))

    await service.ingest([EventIn(event_type=EventType.POST_VIEW, post_id=post.id)], ctx, None)

    stats = await session.get(PostStats, post.id)
    assert stats is not None
    await session.refresh(stats)
    assert stats.views == 0
    assert await session.scalar(select(func.count()).select_from(BehaviorEvent)) == 1


async def test_reading_duration_is_accumulated(
    session: AsyncSession,
    author: User,
    stub_bus: EventBus,
) -> None:
    """Среднее время чтения считается по отчётам об уходе со страницы."""
    post = await make_post(session, author, slug="timed", title_ru="Хронометрированный", views=0)
    service = EventService(session, stub_bus)
    ctx = build_request_context(make_request({}))

    for dwell, depth in ((120, 0.5), (240, 1.0)):
        await service.ingest(
            [
                EventIn(
                    event_type=EventType.POST_SCROLL,
                    post_id=post.id,
                    scroll_depth=depth,
                    dwell_seconds=dwell,
                ),
            ],
            ctx,
            None,
        )

    stats = await session.get(PostStats, post.id)
    assert stats is not None
    await session.refresh(stats)
    assert stats.read_sessions == 2
    assert stats.total_dwell_seconds == 360
    assert stats.avg_dwell_seconds == 180.0
    assert stats.avg_scroll_depth == pytest.approx(0.75)


async def test_completion_rate_is_share_of_reading_sessions(
    session: AsyncSession,
    author: User,
    stub_bus: EventBus,
) -> None:
    """Дочитывание нормируется числом сессий чтения, а не просмотров."""
    post = await make_post(session, author, slug="finished", title_ru="Дочитанный", views=0)
    service = EventService(session, stub_bus)
    ctx = build_request_context(make_request({}))

    leave = EventIn(
        event_type=EventType.POST_SCROLL,
        post_id=post.id,
        scroll_depth=1.0,
        dwell_seconds=300,
    )
    await service.ingest(
        [leave, EventIn(event_type=EventType.POST_READ_COMPLETE, post_id=post.id)],
        ctx,
        None,
    )
    await service.ingest([leave], ctx, None)

    stats = await session.get(PostStats, post.id)
    assert stats is not None
    await session.refresh(stats)
    assert stats.completions == 1
    assert stats.read_sessions == 2
    assert stats.completion_rate == pytest.approx(0.5)


async def test_stats_survive_missing_counter_row(
    session: AsyncSession,
    author: User,
    stub_bus: EventBus,
) -> None:
    """Материал без строки счётчиков получает её при первом же событии."""
    post = await make_post(session, author, slug="fresh-counters", title_ru="Без счётчиков")
    await session.delete(await session.get(PostStats, post.id))
    await session.commit()
    service = EventService(session, stub_bus)
    ctx = build_request_context(make_request({}))

    await service.ingest([EventIn(event_type=EventType.POST_VIEW, post_id=post.id)], ctx, None)

    stats = await session.get(PostStats, post.id)
    assert stats is not None
    assert stats.views == 1
