"""Чтение и правка витрины проектов."""

from urllib.parse import urlparse
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.features.projects.models import Project
from app.features.projects.schemas import (
    ProjectAdminRead,
    ProjectRead,
    ProjectUpdate,
    ProjectWrite,
)
from app.shared.enums import Locale
from app.shared.revalidate import revalidate_frontend

# Что устаревает от правки витрины: тег списка проектов и сама страница.
# Без сброса добавленный проект ждал бы истечения кэша — до пяти минут, — и
# автор решал бы, что сохранение не сработало.
_CACHE_TAGS = ("projects",)
_CACHE_PATHS = ("/projects",)


def _domain_of(href: str) -> str:
    """Домен адреса без `www` — подпись под названием проекта.

    Читателю домен говорит больше, чем полный адрес со схемой и путём, а
    `www` не говорит ничего: это не часть имени, а привычка эпохи.
    """
    host = urlparse(href).hostname or href
    return host.removeprefix("www.")


class ProjectService:
    """Витрина проектов: чтение для читателя, правка для редакции."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def published(self, locale: Locale) -> list[ProjectRead]:
        """Опубликованные проекты в порядке, заданном автором."""
        found = (
            await self._session.scalars(
                select(Project)
                .where(Project.is_published.is_(True))
                # Порядок дополнен именем нарочно: при равных `position`
                # СУБД вправе вернуть строки как угодно, и витрина
                # перетасовывалась бы между запросами сама по себе.
                .order_by(Project.position, Project.name),
            )
        ).all()
        return [
            ProjectRead(
                id=project.id,
                slug=project.slug,
                name=project.name,
                href=project.href,
                domain=project.domain,
                logo_url=project.logo_url,
                since_year=project.since_year,
                summary=(
                    project.summary_en if locale == Locale.EN else project.summary_ru
                ),
                stack=project.stack,
            )
            for project in found
        ]

    async def all_for_admin(self) -> list[ProjectAdminRead]:
        """Все проекты, включая черновики: список в админке."""
        found = (
            await self._session.scalars(
                select(Project).order_by(Project.position, Project.name),
            )
        ).all()
        return [ProjectAdminRead.model_validate(project) for project in found]

    async def create(self, payload: ProjectWrite) -> ProjectAdminRead:
        """Заводит проект; слаг обязан быть свободен."""
        await self._require_free_slug(payload.slug, taken_by=None)
        href = str(payload.href)
        project = Project(
            **payload.model_dump(exclude={"href"}),
            href=href,
            domain=_domain_of(href),
        )
        self._session.add(project)
        await self._flush(payload.slug)
        await self._session.commit()
        await self._forget_cache(f"create:{project.slug}")
        return ProjectAdminRead.model_validate(project)

    async def update(self, project_id: UUID, payload: ProjectUpdate) -> ProjectAdminRead:
        """Меняет присланные поля; домен пересчитывается вместе с адресом."""
        project = await self._session.get(Project, project_id)
        if project is None:
            raise NotFoundError("Проект не найден")

        fields = payload.model_dump(exclude_unset=True)
        slug = fields.get("slug")
        if slug is not None and slug != project.slug:
            await self._require_free_slug(slug, taken_by=project.id)
        href = fields.pop("href", None)
        if href is not None:
            project.href = str(href)
            project.domain = _domain_of(project.href)
        for key, value in fields.items():
            setattr(project, key, value)

        await self._flush(project.slug)
        await self._session.commit()
        await self._forget_cache(f"update:{project.slug}")
        return ProjectAdminRead.model_validate(project)

    async def delete(self, project_id: UUID) -> None:
        """Убирает проект с витрины и из базы."""
        project = await self._session.get(Project, project_id)
        if project is None:
            raise NotFoundError("Проект не найден")
        slug = project.slug
        await self._session.delete(project)
        await self._session.commit()
        await self._forget_cache(f"delete:{slug}")

    async def _require_free_slug(self, slug: str, *, taken_by: UUID | None) -> None:
        """Отвечает 409 до записи, если слаг уже за кем-то числится.

        Проверка не отменяет уникальный индекс — он остаётся единственным
        надёжным сторожем и ловит гонку двух одновременных правок. Она
        избавляет от типового случая: занятый слаг отвергается запросом, не
        доводя транзакцию до отказа драйвера.
        """
        query = select(Project.id).where(Project.slug == slug)
        if taken_by is not None:
            query = query.where(Project.id != taken_by)
        if await self._session.scalar(query) is not None:
            raise ConflictError(f"Проект со слагом «{slug}» уже есть")

    async def _forget_cache(self, reason: str) -> None:
        """Просит фронтенд перерисовать витрину.

        Снятие с публикации сбрасывает кэш наравне с публикацией: убранный
        проект обязан пропасть со страницы так же быстро, как появился.
        """
        await revalidate_frontend(_CACHE_TAGS, _CACHE_PATHS, reason=f"project:{reason}")

    async def _flush(self, slug: str) -> None:
        """Сбрасывает изменения, переводя конфликт слага в понятный ответ.

        Без этого занятый слаг доезжает до базы и возвращается 500-й ошибкой
        драйвера: автор видит «внутренняя ошибка» там, где на деле «такой
        адрес уже занят». Проверять занятость отдельным запросом нельзя —
        между проверкой и вставкой слаг успевает занять кто-то другой, и
        единственный надёжный сторож здесь сама база.

        Запись идёт внутри точки сохранения: откат снимает только её, и
        сессия остаётся пригодной. Полный `rollback` рвал бы транзакцию
        целиком — вместе с тем, что в ней начал вызывающий код.
        """
        try:
            async with self._session.begin_nested():
                await self._session.flush()
        except IntegrityError as error:
            raise ConflictError(f"Проект со слагом «{slug}» уже есть") from error


__all__ = ["ProjectService"]
