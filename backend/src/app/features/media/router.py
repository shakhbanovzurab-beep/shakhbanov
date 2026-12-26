"""Эндпоинты загрузки файлов."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from pydantic import BaseModel

from app.core.deps import CurrentUserDep, RedisDep, SessionDep
from app.core.ratelimit import WriteRateLimit
from app.features.comments.models import CommentAttachment
from app.features.media.quota import UploadQuota
from app.features.media.service import MAX_UPLOAD_BYTES, MediaService, read_bounded

router = APIRouter(prefix="/media", tags=["media"])


class UploadResult(BaseModel):
    """Ссылка на загруженный файл."""

    key: str
    url: str
    size: int
    content_type: str
    # Идентификатор вложения — только для загрузки под комментарий. Он же
    # уходит в `attachment_ids` формы отправки.
    attachment_id: UUID | None = None


def get_service() -> MediaService:
    """Зависимость: сервис хранилища."""
    return MediaService()


def get_quota(redis: RedisDep) -> UploadQuota:
    """Зависимость: суточная квота загрузок."""
    return UploadQuota(redis)


ServiceDep = Annotated[MediaService, Depends(get_service)]
QuotaDep = Annotated[UploadQuota, Depends(get_quota)]


@router.post(
    "/upload",
    status_code=status.HTTP_201_CREATED,
    summary="Загрузить файл",
    dependencies=[WriteRateLimit],
)
async def upload(  # noqa: PLR0917 — все параметры суть зависимости FastAPI
    service: ServiceDep,
    quota: QuotaDep,
    session: SessionDep,
    user: CurrentUserDep,
    file: Annotated[UploadFile, File(description="Файл до 25 МБ")],
    purpose: Annotated[
        Literal["media", "comment"],
        Query(description="Назначение файла: витрина или вложение к комментарию"),
    ] = "media",
) -> UploadResult:
    """Принимает файл, проверяет тип, размер, квоту и содержимое.

    При `purpose=comment` заводится строка вложения без комментария: файл
    существует до того, как форма отправлена. Прежде такой строки не заводил
    никто, а столбец был NOT NULL — вся ветка вложений к комментариям была
    недостижима, и таблица за всё время осталась пустой.
    """
    data = await read_bounded(file, MAX_UPLOAD_BYTES)
    await quota.reserve(user.id, len(data))

    content_type = file.content_type or "application/octet-stream"
    # Файл под комментарий проверяется гардрейлом всегда, кем бы ни был
    # загрузивший: он появится под чужим текстом на публичной странице.
    trusted = user.is_staff and purpose == "media"
    key = await service.upload(data, content_type, trusted=trusted)

    attachment_id: UUID | None = None
    if purpose == "comment":
        attachment = CommentAttachment(
            file_name=(file.filename or "file")[:255],
            file_size=len(data),
            content_type=content_type,
            storage_key=key,
            uploaded_by_id=user.id,
        )
        session.add(attachment)
        await session.commit()
        attachment_id = attachment.id

    return UploadResult(
        key=key,
        url=service.public_url(key),
        size=len(data),
        content_type=content_type,
        attachment_id=attachment_id,
    )
