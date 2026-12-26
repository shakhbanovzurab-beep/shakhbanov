"""Схемы витрины проектов и её админки."""

from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, HttpUrl

from app.core.config import settings


def _safe_asset_url(value: str) -> str:
    """Логотип — файл из статики фронтенда или из своего хранилища.

    Чужой адрес отвергается по двум причинам сразу. Первая: он попадает в
    атрибут `src` на странице читателя, и `javascript:` или `data:` там
    оказаться не должны. Вторая: логотип рисует оптимизатор картинок Next,
    а он ходит только на заранее перечисленные хосты — картинка с любого
    другого не «покажется чуть хуже», а уронит рендер всей витрины.

    `//host/logo.png` отвергается вместе с остальными, хотя и начинается со
    слэша: браузер подставит к нему свою схему и пойдёт за картинкой на
    чужой хост — то есть это внешний адрес, замаскированный под локальный.
    """
    if value.startswith("//"):
        message = "Адрес логотипа не может начинаться с «//»"
        raise ValueError(message)
    if value.startswith("/"):
        return value
    if value.startswith(f"{settings.s3_public_base_url.rstrip('/')}/"):
        return value
    message = (
        "Логотип берётся из статики сайта («/projects/...») или загружается "
        "в медиатеку — сторонние адреса не принимаются"
    )
    raise ValueError(message)


# Ограничения объявлены по одному разу и переиспользуются формой создания и
# формой правки: разъехавшись, они дали бы админку, которая принимает то,
# что не принимает эндпоинт.
Slug = Annotated[str, Field(min_length=1, max_length=140, pattern=r"^[a-z0-9-]+$")]
Name = Annotated[str, Field(min_length=1, max_length=120)]
Href = Annotated[HttpUrl, Field(description="Адрес сайта проекта")]
LogoUrl = Annotated[str, Field(min_length=1, max_length=500), AfterValidator(_safe_asset_url)]
Summary = Annotated[str, Field(min_length=1, max_length=600)]
# Год ограничен снизу и сверху нарочно: опечатка в годе — самая частая, и
# «проект с 20255 года» уехал бы на витрину молча.
SinceYear = Annotated[int, Field(ge=1990, le=2100)]
Stack = Annotated[list[Annotated[str, Field(min_length=1, max_length=40)]], Field(max_length=8)]


class ProjectRead(BaseModel):
    """Проект на языке читателя — то, что уходит на витрину."""

    id: UUID
    slug: str
    name: str
    href: str
    domain: str
    logo_url: str
    since_year: int
    summary: str
    stack: list[str]


class ProjectAdminRead(BaseModel):
    """Проект целиком: оба языка и признак публикации — для админки."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    slug: str
    name: str
    href: str
    domain: str
    logo_url: str
    since_year: int
    summary_ru: str
    summary_en: str
    stack: list[str]
    position: int
    is_published: bool


class ProjectWrite(BaseModel):
    """Создание проекта из админки.

    `domain` здесь нет: он выводится из `href` при записи. Отдельное поле
    разъехалось бы с адресом на первой же правке — карточка вела бы на один
    сайт, а подписана была бы другим.
    """

    slug: Slug
    name: Name
    href: Href
    logo_url: LogoUrl
    since_year: SinceYear
    summary_ru: Summary
    summary_en: Summary
    stack: Stack = []
    position: int = 0
    is_published: bool = False


class ProjectUpdate(BaseModel):
    """Правка проекта: меняется то, что прислали, остальное остаётся."""

    slug: Slug | None = None
    name: Name | None = None
    href: Href | None = None
    logo_url: LogoUrl | None = None
    since_year: SinceYear | None = None
    summary_ru: Summary | None = None
    summary_en: Summary | None = None
    stack: Stack | None = None
    position: int | None = None
    is_published: bool | None = None


__all__ = ["ProjectAdminRead", "ProjectRead", "ProjectUpdate", "ProjectWrite"]
