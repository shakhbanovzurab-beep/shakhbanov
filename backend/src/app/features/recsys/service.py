"""Рекомендательный сервис: от запроса до готовой выдачи."""

import time
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

from qdrant_client.models import FieldCondition, Filter, MatchValue
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.vectors import POSTS_COLLECTION, get_qdrant
from app.features.events.models import UserProfileFeature
from app.features.posts.models import Post
from app.features.posts.repository import PostRepository
from app.features.posts.service import PostService
from app.features.recsys.models import ModelVersion, RankingConfig, RecommendationLog, SurfaceConfig
from app.features.recsys.personalised import PersonalisedRanking
from app.features.recsys.schemas import RecommendationItem, RecommendationResponse, RecReason
from app.features.recsys.serving import freshness_score, history_affinity
from app.features.users.models import UserSettings
from app.shared.enums import ColdStartStrategy, Locale, RecSurface

log = get_logger(__name__)

COLD_START_VERSION = "cold-start"


class RecommendationService(PersonalisedRanking):
    """Собирает персональную выдачу и записывает, что именно было показано."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._posts = PostRepository(session)
        self._post_service = PostService(session)

    # --- Конфигурация ---

    async def active_config(self) -> RankingConfig:
        """Активные веса ранжирования; при их отсутствии — значения по умолчанию."""
        config = await self._session.scalar(
            select(RankingConfig).where(RankingConfig.is_active.is_(True)),
        )
        if config is None:
            config = RankingConfig(is_active=True, name="default")
            self._session.add(config)
            await self._session.commit()
        return config

    async def active_model(self) -> ModelVersion | None:
        """Активная версия обученной модели, если она есть."""
        model: ModelVersion | None = await self._session.scalar(
            select(ModelVersion).where(ModelVersion.is_active.is_(True)),
        )
        return model

    async def surface_config(self, surface: RecSurface) -> SurfaceConfig:
        """Настройки поверхности; создаёт запись при первом обращении."""
        row = await self._session.scalar(
            select(SurfaceConfig).where(SurfaceConfig.surface == surface),
        )
        if row is None:
            row = SurfaceConfig(surface=surface)
            self._session.add(row)
            await self._session.commit()
        return row

    # --- Выдача ---

    async def recommend(
        self,
        surface: RecSurface,
        locale: Locale,
        *,
        user_id: UUID | None = None,
        anonymous_id: str | None = None,
        exclude: list[UUID] | None = None,
        limit: int | None = None,
    ) -> RecommendationResponse:
        """Главный вход: возвращает выдачу и регистрирует показ."""
        started = time.perf_counter()
        surface_cfg = await self.surface_config(surface)
        slots = limit or surface_cfg.slot_count
        request_id = uuid4()

        if not surface_cfg.is_enabled:
            return RecommendationResponse(
                request_id=request_id,
                surface=surface,
                strategy="disabled",
                model_version=COLD_START_VERSION,
                items=[],
            )

        config = await self.active_config()
        model = await self.active_model()
        profile = await self._profile_for(user_id)

        if model is None or profile is None:
            items, strategy = await self._cold_start(
                config=config,
                locale=locale,
                slots=slots,
                exclude=exclude,
            )
            version = COLD_START_VERSION
        else:
            items, strategy = await self._personalised(
                model=model,
                config=config,
                profile=profile,
                locale=locale,
                slots=slots,
                exclude=exclude,
            )
            version = model.version
            if not items:
                # Пул ANN на языке читателя пуст: точки, залитые до появления
                # языков в payload, или версия, в которой мало материалов.
                # Пустой блок хуже холодного старта на том же языке.
                items, strategy = await self._cold_start(
                    config=config,
                    locale=locale,
                    slots=slots,
                    exclude=exclude,
                )
                version = COLD_START_VERSION

        await self._log_request(
            request_id=request_id,
            surface=surface,
            version=version,
            strategy=strategy,
            user_id=user_id,
            anonymous_id=anonymous_id,
            items=items,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        return RecommendationResponse(
            request_id=request_id,
            surface=surface,
            strategy=strategy,
            model_version=version,
            items=items,
        )

    async def _cold_start(
        self,
        *,
        config: RankingConfig,
        locale: Locale,
        slots: int,
        exclude: list[UUID] | None,
    ) -> tuple[list[RecommendationItem], str]:
        """Выдача для читателя, о котором ничего не известно."""
        strategy = config.cold_start_strategy
        if strategy == ColdStartStrategy.FRESH:
            posts = list(await self._posts.list_fresh(slots + len(exclude or []), locale))
        else:
            posts = list(await self._posts.list_popular(slots + len(exclude or []), locale))

        blocked = set(exclude or [])
        chosen = [post for post in posts if post.id not in blocked][:slots]
        return [
            RecommendationItem(
                post=self._post_service.to_card(post, locale),
                score=round(1.0 - index / max(1, slots), 4),
                position=index,
                reason=(
                    RecReason.FRESH if strategy == ColdStartStrategy.FRESH else RecReason.POPULAR
                ),
            )
            for index, post in enumerate(chosen)
        ], strategy.value

    async def rank_by_affinity(self, posts: Sequence[Post], user_id: UUID) -> list[Post]:
        """Переставляет материалы под интересы читателя, сохраняя их состав.

        Отличается от основной выдачи задачей. Та отвечает на вопрос «что
        почитать» и выбирает из всего каталога вектором в Qdrant. Здесь состав
        задан извне — это материалы недели для дайджеста, — и нужен только
        порядок: то, что ближе к прошлому чтению, стоит выше.

        Отсюда и способ: близость раздела к истории чтения, без обращения к
        модели и векторному хранилищу. Дайджест уходит раз в неделю пачкой по
        двести адресатов, и запрос в Qdrant на каждого стоил бы дороже, чем
        весь выигрыш от порядка. Свежесть остаётся вторым слагаемым — иначе
        письмо каждую неделю открывалось бы одним и тем же разделом.

        Выключенная персонализация и отсутствие профиля дают исходный порядок:
        для дайджеста это «сначала свежее», и это честный ответ, а не ошибка.
        """
        profile = await self._profile_for(user_id)
        if profile is None:
            return list(posts)

        config = await self.active_config()
        affinity = profile.category_affinity or {}
        weights = config.normalized_weights()

        def rank(post: Post) -> float:
            return weights["reading_history"] * history_affinity(post, affinity) + weights[
                "freshness"
            ] * freshness_score(post.published_at, config.freshness_half_life_days)

        return sorted(posts, key=rank, reverse=True)

    async def _profile_for(self, user_id: UUID | None) -> UserProfileFeature | None:
        """Профиль читателя — если он вообще есть и если он разрешён.

        Тумблер «Персональная лента» в кабинете до сих пор не читал никто:
        выключенный, он ничего не менял, и выдача оставалась персональной.
        Настройка, которая ничего не делает, хуже отсутствующей — она обещает
        приватность, которой нет.

        Отключённая персонализация означает возврат к холодному старту: та же
        лента, что видит гость, — популярное и свежее. Собранный профиль при
        этом не удаляется: тумблер управляет показом, а не хранением, и
        включить ленту обратно должно быть можно без потери истории. Удаление
        самих данных — это удаление аккаунта, и оно рядом, на той же вкладке.
        """
        if user_id is None:
            return None
        allowed = await self._session.scalar(
            select(UserSettings.personalized_feed).where(UserSettings.user_id == user_id),
        )
        # Отсутствие строки настроек — это согласие по умолчанию: так же
        # ведёт себя и схема профиля.
        if allowed is False:
            return None
        return await self._session.get(UserProfileFeature, user_id)

    async def _log_request(
        self,
        *,
        request_id: UUID,
        surface: RecSurface,
        version: str,
        strategy: str,
        user_id: UUID | None,
        anonymous_id: str | None,
        items: list[RecommendationItem],
        latency_ms: int,
    ) -> None:
        """Записывает показ: без этого CTR@k и покрытие каталога не посчитать."""
        self._session.add(
            RecommendationLog(
                created_at=datetime.now(UTC),
                request_id=request_id,
                user_id=user_id,
                anonymous_id=anonymous_id,
                surface=surface,
                model_version=version,
                strategy=strategy,
                post_ids=[str(item.post.id) for item in items],
                scores=[item.score for item in items],
                latency_ms=latency_ms,
            ),
        )
        await self._session.commit()

    async def similar_to(
        self,
        post: Post,
        locale: Locale,
        limit: int = 3,
    ) -> list[RecommendationItem]:
        """«Похожее» на странице статьи — ANN по вектору самого материала."""
        hits = await get_qdrant().query_points(
            collection_name=POSTS_COLLECTION,
            query=str(post.id),
            limit=limit + 1,
            query_filter=Filter(
                must=[FieldCondition(key="locales", match=MatchValue(value=locale.value))],
            ),
        )
        ids = [UUID(str(p.id)) for p in hits.points if UUID(str(p.id)) != post.id][:limit]
        cards = await self._post_service.cards_by_ids(ids, locale)
        return [
            RecommendationItem(
                post=card,
                score=1.0 - index * 0.1,
                position=index,
                reason=RecReason.SIMILAR,
            )
            for index, card in enumerate(cards)
        ]
