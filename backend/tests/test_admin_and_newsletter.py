"""Агрегаты админки, настройки RecSys и подписка на письмо."""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.features.admin.service import AdminService, _delta
from app.features.comments.schemas import CommentCreate
from app.features.comments.service import CommentService
from app.features.events.models import BehaviorEvent
from app.features.media.service import MediaService
from app.features.newsletter.service import NewsletterService
from app.features.recsys.models import RankingConfig, RecommendationLog
from app.features.recsys.service import RecommendationService
from app.models import User
from app.shared.enums import EventType, Locale, PostStatus, RecSurface
from tests.conftest import OUTBOX, make_post

API = "/api/v1"


# --- Тренды ---


def test_delta_detects_growth() -> None:
    assert _delta(120, 100) == ("+20.0%", "up")


def test_delta_detects_decline() -> None:
    text, trend = _delta(80, 100)
    assert trend == "down"
    assert text.startswith("−")


def test_delta_treats_tiny_change_as_flat() -> None:
    assert _delta(1000, 1001)[1] == "flat"


def test_delta_handles_zero_baseline() -> None:
    assert _delta(10, 0) == ("+100%", "up")
    assert _delta(0, 0) == ("0%", "flat")


# --- Дашборд ---


async def test_dashboard_has_four_kpis(session: AsyncSession) -> None:
    dashboard = await AdminService(session).dashboard()

    assert {k.key for k in dashboard.kpis} == {"views", "completion", "subscribers", "rec_ctr"}


async def test_dashboard_counts_views_in_window(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="viewed", title_ru="Просмотренный")
    now = datetime.now(UTC)
    session.add_all(
        [
            BehaviorEvent(
                occurred_at=now - timedelta(days=1),
                event_type=EventType.POST_VIEW,
                post_id=post.id,
            )
            for _ in range(3)
        ],
    )
    session.add(
        BehaviorEvent(
            occurred_at=now - timedelta(days=60),
            event_type=EventType.POST_VIEW,
            post_id=post.id,
        ),
    )
    await session.commit()

    kpis = {k.key: k for k in (await AdminService(session).dashboard()).kpis}

    assert kpis["views"].value == "3"


async def test_dashboard_queue_flags_urgent_work(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="q", title_ru="Очередь")
    await CommentService(session).create(post.id, CommentCreate(body_md="Вопрос"), author)

    queue = (await AdminService(session).dashboard()).queue

    moderation = next(item for item in queue if item.route == "moderation")
    assert moderation.is_urgent


async def test_top_posts_sorted_by_views(session: AsyncSession, author: User) -> None:
    await make_post(session, author, slug="quiet", title_ru="Тихий", views=10)
    await make_post(session, author, slug="loud", title_ru="Громкий", views=9000)

    top = await AdminService(session).top_posts()

    assert [p.slug for p in top] == ["loud", "quiet"]
    assert top[0].position == 1


async def test_post_counters_split_by_status(session: AsyncSession, author: User) -> None:
    await make_post(session, author, slug="pub", title_ru="Опубликован")
    await make_post(session, author, slug="dr", title_ru="Черновик", status=PostStatus.DRAFT)

    counters = await AdminService(session).post_counters()

    assert counters.published == 1
    assert counters.draft == 1
    assert counters.all == 2


async def test_admin_endpoints_require_staff(client: AsyncClient) -> None:
    assert (await client.get(f"{API}/admin/dashboard")).status_code == 401


# --- Качество выдачи ---


async def test_ctr_counts_only_top_positions(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="rec", title_ru="Рекомендованный")
    now = datetime.now(UTC)
    session.add_all(
        [
            BehaviorEvent(
                occurred_at=now,
                event_type=EventType.POST_IMPRESSION,
                post_id=post.id,
                position=position,
                surface=RecSurface.HOME_CAROUSEL,
            )
            for position in range(8)
        ],
    )
    session.add(
        BehaviorEvent(
            occurred_at=now,
            event_type=EventType.REC_CLICK,
            post_id=post.id,
            position=1,
            surface=RecSurface.HOME_CAROUSEL,
        ),
    )
    await session.commit()

    quality = await AdminService(session).recommendation_quality()

    # Показов в первых четырёх позициях ровно 4, клик один.
    assert quality.ctr_at_4 == pytest.approx(0.25)


async def test_quality_metrics_are_zero_without_data(session: AsyncSession) -> None:
    quality = await AdminService(session).recommendation_quality()

    assert quality.ctr_at_4 == 0.0
    assert quality.catalog_coverage == 0.0


# --- Веса ранжирования ---


async def test_ranking_config_is_created_on_demand(session: AsyncSession) -> None:
    config = await RecommendationService(session).active_config()

    assert config.is_active
    assert config.weight_content_similarity > 0


async def test_weights_are_normalised_to_one(session: AsyncSession) -> None:
    config = RankingConfig(
        is_active=True,
        weight_content_similarity=70,
        weight_reading_history=45,
        weight_freshness=60,
        weight_popularity=30,
        weight_diversity=25,
    )

    weights = config.normalized_weights()

    assert sum(weights.values()) == pytest.approx(1.0)
    assert weights["content_similarity"] > weights["diversity"]


async def test_zero_weights_fall_back_to_uniform(session: AsyncSession) -> None:
    config = RankingConfig(
        weight_content_similarity=0,
        weight_reading_history=0,
        weight_freshness=0,
        weight_popularity=0,
        weight_diversity=0,
    )

    weights = config.normalized_weights()

    assert sum(weights.values()) == pytest.approx(1.0)
    assert len(set(weights.values())) == 1


async def test_surface_config_defaults_to_enabled(session: AsyncSession) -> None:
    config = await RecommendationService(session).surface_config(RecSurface.SIDEBAR)

    assert config.is_enabled
    assert config.slot_count > 0


async def test_disabled_surface_returns_nothing(session: AsyncSession, author: User) -> None:
    await make_post(session, author, slug="any", title_ru="Любой")
    service = RecommendationService(session)
    config = await service.surface_config(RecSurface.SIDEBAR)
    config.is_enabled = False
    await session.commit()

    response = await service.recommend(RecSurface.SIDEBAR, Locale.RU)

    assert response.items == []
    assert response.strategy == "disabled"


async def test_cold_start_serves_popular_posts(session: AsyncSession, author: User) -> None:
    await make_post(session, author, slug="a", title_ru="А", views=5, trending=1.0)
    await make_post(session, author, slug="b", title_ru="Б", views=500, trending=90.0)

    response = await RecommendationService(session).recommend(
        RecSurface.HOME_CAROUSEL,
        Locale.RU,
        limit=2,
    )

    assert response.model_version == "cold-start"
    assert [item.post.slug for item in response.items] == ["b", "a"]


async def test_recommendation_is_logged(session: AsyncSession, author: User) -> None:
    await make_post(session, author, slug="logged", title_ru="Записанный")

    await RecommendationService(session).recommend(RecSurface.HOME_CAROUSEL, Locale.RU)

    assert await session.scalar(select(func.count()).select_from(RecommendationLog)) == 1


async def test_excluded_posts_are_not_recommended(session: AsyncSession, author: User) -> None:
    keep = await make_post(session, author, slug="keep", title_ru="Оставить", trending=1.0)
    skip = await make_post(session, author, slug="skip", title_ru="Пропустить", trending=99.0)

    response = await RecommendationService(session).recommend(
        RecSurface.HOME_CAROUSEL,
        Locale.RU,
        exclude=[skip.id],
    )

    assert [item.post.slug for item in response.items] == [keep.slug]


# --- Подписка ---


async def test_subscribe_creates_subscriber(session: AsyncSession) -> None:
    subscriber = await NewsletterService(session).subscribe("reader@example.com", Locale.RU)

    assert subscriber.email == "reader@example.com"
    assert not subscriber.is_confirmed
    assert subscriber.unsubscribe_token


async def test_subscribe_is_idempotent(session: AsyncSession) -> None:
    service = NewsletterService(session)

    first = await service.subscribe("dup@example.com", Locale.RU)
    second = await service.subscribe("DUP@Example.com", Locale.RU)

    assert first.id == second.id


async def test_subscribe_sends_a_confirmation_letter(session: AsyncSession) -> None:
    """Письмо действительно уходит.

    Прежде метод только писал строку в базу, а эндпоинт отвечал
    `{"status": "sent"}` — сообщал читателю о письме, которого не было. Ни
    один адрес не подтверждался, и счётчик активных подписчиков навсегда
    оставался нулём.
    """
    OUTBOX.clear()

    subscriber = await NewsletterService(session).subscribe("hello@example.com", Locale.RU)

    assert [letter["to"] for letter in OUTBOX] == ["hello@example.com"]
    assert subscriber.confirm_token is not None
    assert subscriber.confirm_token in OUTBOX[0]["text"]


async def test_confirm_marks_subscriber(session: AsyncSession) -> None:
    service = NewsletterService(session)
    subscriber = await service.subscribe("confirm@example.com", Locale.RU)
    assert subscriber.confirm_token is not None

    confirmed = await service.confirm(subscriber.confirm_token)

    assert confirmed.is_confirmed
    assert await service.active_count() == 1


async def test_unsubscribe_token_cannot_confirm(session: AsyncSession) -> None:
    """Токены разведены: ссылка отписки не подтверждает адрес.

    Раньше подтверждение и отписка ходили по одному значению, и ссылка
    «отписаться» из письма подтверждала бы адрес, будь она открыта на другом
    маршруте.
    """
    service = NewsletterService(session)
    subscriber = await service.subscribe("split@example.com", Locale.RU)

    with pytest.raises(NotFoundError):
        await service.confirm(subscriber.unsubscribe_token)


async def test_confirm_token_burns_after_use(session: AsyncSession) -> None:
    """Второй переход по ссылке подтверждения отклоняется."""
    service = NewsletterService(session)
    subscriber = await service.subscribe("once@example.com", Locale.RU)
    assert subscriber.confirm_token is not None
    token = subscriber.confirm_token

    await service.confirm(token)

    with pytest.raises(NotFoundError):
        await service.confirm(token)


async def test_unsubscribe_removes_from_active(session: AsyncSession) -> None:
    service = NewsletterService(session)
    subscriber = await service.subscribe("bye@example.com", Locale.RU)
    assert subscriber.confirm_token is not None
    await service.confirm(subscriber.confirm_token)

    await service.unsubscribe(subscriber.unsubscribe_token)

    assert await service.active_count() == 0


async def test_resubscribe_reactivates(session: AsyncSession) -> None:
    service = NewsletterService(session)
    subscriber = await service.subscribe("again@example.com", Locale.RU)
    await service.unsubscribe(subscriber.unsubscribe_token)

    await service.subscribe("again@example.com", Locale.RU)

    assert subscriber.unsubscribed_at is None


async def test_bad_token_is_rejected(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await NewsletterService(session).confirm("не-тот-токен")


async def test_subscribe_endpoint_hides_existing_addresses(client: AsyncClient) -> None:
    first = await client.post(f"{API}/newsletter/subscribe", json={"email": "x@example.com"})
    second = await client.post(f"{API}/newsletter/subscribe", json={"email": "x@example.com"})

    assert first.status_code == second.status_code == 202
    assert first.json() == second.json()


# --- Медиа ---


def test_media_key_hides_original_filename() -> None:
    key = MediaService.build_key("uploads", "image/png")

    assert key.startswith("uploads/")
    assert key.endswith(".png")
    assert " " not in key


def test_media_rejects_unsupported_type() -> None:
    with pytest.raises(ConflictError):
        MediaService._validate("application/x-msdownload", 100)


def test_media_rejects_oversized_file() -> None:
    with pytest.raises(ConflictError):
        MediaService._validate("image/png", 100 * 1024 * 1024)


async def test_cold_start_after_reload_from_database(
    session: AsyncSession,
    author: User,
) -> None:
    """Конфигурация, прочитанная из базы, а не созданная в этой же сессии.

    Именно на этом пути падала выдача: колонка cold_start_strategy была
    объявлена обычной строкой и возвращала str вместо члена перечисления.
    """
    await make_post(session, author, slug="reloaded", title_ru="Перечитанный", trending=5.0)
    session.add(RankingConfig(is_active=True, name="default"))
    await session.commit()
    session.expunge_all()

    response = await RecommendationService(session).recommend(
        RecSurface.HOME_CAROUSEL,
        Locale.RU,
    )

    assert response.strategy == "popular"
    assert [item.post.slug for item in response.items] == ["reloaded"]
