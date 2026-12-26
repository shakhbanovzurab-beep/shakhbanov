"""Эндпоинты витрины проектов: чтение для сайта, правка для админки."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, status

from app.core.deps import EditorUserDep, SessionDep, StaffUserDep
from app.features.projects.schemas import (
    ProjectAdminRead,
    ProjectRead,
    ProjectUpdate,
    ProjectWrite,
)
from app.features.projects.service import ProjectService
from app.shared.context import ContextDep

router = APIRouter(prefix="/projects", tags=["projects"])
# Правка живёт под общим префиксом админки, а не рядом с публичным чтением:
# по адресу видно, кому эндпоинт адресован, и правило доступа на прокси не
# приходится выписывать для каждого метода отдельно.
admin_router = APIRouter(prefix="/admin/projects", tags=["admin"])


def get_service(session: SessionDep) -> ProjectService:
    """Зависимость: сервис витрины на сессии запроса."""
    return ProjectService(session)


ServiceDep = Annotated[ProjectService, Depends(get_service)]
ProjectId = Annotated[UUID, Path(description="Идентификатор проекта")]


@router.get("", summary="Проекты автора")
async def list_projects(service: ServiceDep, ctx: ContextDep) -> list[ProjectRead]:
    """Опубликованные проекты на языке читателя."""
    return await service.published(ctx.locale)


@admin_router.get("", summary="Все проекты")
async def list_all_projects(service: ServiceDep, _: StaffUserDep) -> list[ProjectAdminRead]:
    """Список для админки: с черновиками и обоими языками."""
    return await service.all_for_admin()


@admin_router.post("", status_code=status.HTTP_201_CREATED, summary="Добавить проект")
async def create_project(
    payload: ProjectWrite,
    service: ServiceDep,
    _: EditorUserDep,
) -> ProjectAdminRead:
    """Заводит проект. На витрину он попадёт, только если опубликован."""
    return await service.create(payload)


@admin_router.patch("/{project_id}", summary="Правка проекта")
async def update_project(
    project_id: ProjectId,
    payload: ProjectUpdate,
    service: ServiceDep,
    _: EditorUserDep,
) -> ProjectAdminRead:
    """Меняет присланные поля проекта."""
    return await service.update(project_id, payload)


@admin_router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить проект",
)
async def delete_project(project_id: ProjectId, service: ServiceDep, _: EditorUserDep) -> None:
    """Убирает проект с витрины насовсем."""
    await service.delete(project_id)


__all__ = ["admin_router", "router"]
