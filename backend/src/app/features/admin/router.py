"""Эндпоинты админки."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.deps import AdminUserDep, EditorUserDep, SessionDep, StaffUserDep
from app.core.pagination import PageParams
from app.features.admin.schemas import DashboardRead, PostCounters, PostRow
from app.features.admin.service import AdminService
from app.features.leo.schemas import AgentActionRead, LeoUsageStats
from app.features.leo.service import LeoService
from app.features.recsys.models import RankingConfig, SurfaceConfig
from app.features.recsys.schemas import (
    QualityMetrics,
    RankingConfigRead,
    RankingConfigUpdate,
    SurfaceRead,
    SurfaceUpdate,
)
from app.features.recsys.service import RecommendationService
from app.shared.enums import PostStatus, RecSurface

router = APIRouter(prefix="/admin", tags=["admin"])


def get_service(session: SessionDep) -> AdminService:
    """Зависимость: агрегаты админки на сессии запроса."""
    return AdminService(session)


ServiceDep = Annotated[AdminService, Depends(get_service)]
PageDep = Annotated[PageParams, Depends()]


@router.get("/dashboard", summary="Дашборд")
async def dashboard(service: ServiceDep, _: StaffUserDep) -> DashboardRead:
    """KPI, график просмотров, здоровье системы, очереди и топ материалов."""
    return await service.dashboard()


@router.get("/posts", summary="Список материалов")
async def list_posts(
    service: ServiceDep,
    _: StaffUserDep,
    page: PageDep,
    status: PostStatus | None = None,
) -> list[PostRow]:
    """Таблица материалов с фильтром по статусу."""
    return await service.list_posts(status, page.limit, page.offset)


@router.get("/posts/counters", summary="Счётчики вкладок")
async def post_counters(service: ServiceDep, _: StaffUserDep) -> PostCounters:
    """Числа для вкладок «Все», «Опубликованы», «Черновики», «Запланированы»."""
    return await service.post_counters()


@router.get("/recsys/quality", summary="Качество выдачи")
async def recommendation_quality(
    service: ServiceDep,
    _: EditorUserDep,
    days: Annotated[int, Query(ge=1, le=90)] = 7,
) -> QualityMetrics:
    """CTR@4, дочитываемость перехода, покрытие каталога и доля повторов."""
    return await service.recommendation_quality(days)


@router.get("/recsys/ranking", summary="Веса ранжирования")
async def get_ranking(session: SessionDep, _: EditorUserDep) -> RankingConfigRead:
    """Активная конфигурация переранжирования."""
    config = await RecommendationService(session).active_config()
    return RankingConfigRead.model_validate(config)


@router.patch("/recsys/ranking", summary="Правка весов")
async def update_ranking(
    payload: RankingConfigUpdate,
    session: SessionDep,
    admin: AdminUserDep,
) -> RankingConfigRead:
    """Меняет веса; сумма нормируется при построении выдачи."""
    config: RankingConfig = await RecommendationService(session).active_config()
    fields = {
        "content_similarity": "weight_content_similarity",
        "reading_history": "weight_reading_history",
        "freshness": "weight_freshness",
        "popularity": "weight_popularity",
        "diversity": "weight_diversity",
    }
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(config, fields.get(key, key), value)
    config.updated_by_id = admin.id
    await session.commit()
    return RankingConfigRead.model_validate(config)


@router.get("/recsys/surfaces", summary="Поверхности выдачи")
async def list_surfaces(session: SessionDep, _: EditorUserDep) -> list[SurfaceRead]:
    """Все поверхности с их CTR."""
    service = RecommendationService(session)
    return [
        SurfaceRead.model_validate(await service.surface_config(surface))
        for surface in RecSurface
    ]


@router.patch("/recsys/surfaces/{surface}", summary="Включение поверхности")
async def update_surface(
    surface: RecSurface,
    payload: SurfaceUpdate,
    session: SessionDep,
    _: AdminUserDep,
) -> SurfaceRead:
    """Включает или выключает поверхность и задаёт число слотов."""
    config: SurfaceConfig = await RecommendationService(session).surface_config(surface)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(config, key, value)
    await session.commit()
    return SurfaceRead.model_validate(config)


@router.get("/leo/actions", summary="Журнал действий агента")
async def leo_actions(
    session: SessionDep,
    _: AdminUserDep,
    conversation_id: Annotated[UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AgentActionRead]:
    """Что агент менял в интерфейсе читателя: блок, что было и что стало.

    Раздел закрыт правами администратора: журнал показывает содержимое чужого
    ноутбука, и открывать его шире, чем сам диалог, было бы странно.
    """
    found = await LeoService(session).recent_actions(conversation_id, limit)
    return [AgentActionRead.model_validate(item) for item in found]


@router.get("/leo/usage", summary="Расход Leo")
async def leo_usage(session: SessionDep, _: AdminUserDep) -> LeoUsageStats:
    """Диалоги, средняя длина, стоимость и открытые жалобы за неделю."""
    return await LeoService(session).usage_stats()
