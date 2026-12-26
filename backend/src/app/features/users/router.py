"""Эндпоинты кабинета и публичной страницы автора."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Path, Response, UploadFile, status

from app.core.deps import CurrentUserDep, RedisDep, SessionDep
from app.core.ratelimit import AuthRateLimit, WriteRateLimit
from app.features.auth.codes import LoginCodes
from app.features.auth.cookies import clear_auth_cookies
from app.features.media.quota import UploadQuota
from app.features.media.service import AVATAR_MAX_BYTES, MediaService, read_bounded
from app.features.users import digest
from app.features.users.email_change import EmailChangeService
from app.features.users.schemas import (
    AccountDelete,
    AuthorProfile,
    ConfirmCodeRequest,
    DigestUnsubscribe,
    EmailChangeConfirm,
    EmailChangeStart,
    PendingEmailChange,
    UserRead,
    UserSettingsRead,
    UserSettingsUpdate,
    UserUpdate,
)
from app.features.users.service import UserService
from app.shared.context import ContextDep

router = APIRouter(tags=["users"])

SlugPath = Annotated[str, Path(pattern=r"^[a-z0-9-]{1,140}$", description="Слаг автора")]


def get_service(session: SessionDep) -> UserService:
    """Зависимость: сервис пользователей на сессии запроса."""
    return UserService(session)


def get_email_service(session: SessionDep) -> EmailChangeService:
    """Зависимость: сервис смены почты на сессии запроса."""
    return EmailChangeService(session)


def get_quota(redis: RedisDep) -> UploadQuota:
    """Зависимость: суточная квота загрузок."""
    return UploadQuota(redis)


ServiceDep = Annotated[UserService, Depends(get_service)]
EmailDep = Annotated[EmailChangeService, Depends(get_email_service)]
QuotaDep = Annotated[UploadQuota, Depends(get_quota)]


@router.get("/me", summary="Мой профиль")
async def get_me(user: CurrentUserDep, service: ServiceDep) -> UserRead:
    """Профиль текущего пользователя вместе с настройками и сменой почты."""
    return await service.profile(user)


@router.patch("/me", summary="Правка профиля", dependencies=[WriteRateLimit])
async def update_me(
    payload: UserUpdate,
    service: ServiceDep,
    user: CurrentUserDep,
) -> UserRead:
    """Обновляет имя, описание, аватар, язык и тему."""
    return await service.update_profile(user, payload)


@router.patch("/me/settings", summary="Правка настроек", dependencies=[WriteRateLimit])
async def update_settings(
    payload: UserSettingsUpdate,
    service: ServiceDep,
    user: CurrentUserDep,
    ctx: ContextDep,
) -> UserSettingsRead:
    """Обновляет переключатели кабинета; тумблер дайджеста — это согласие."""
    return UserSettingsRead.model_validate(
        await service.update_settings(user, payload, ip=ctx.ip_address),
    )


@router.put("/me/avatar", summary="Загрузить аватар", dependencies=[WriteRateLimit])
async def upload_avatar(
    service: ServiceDep,
    quota: QuotaDep,
    user: CurrentUserDep,
    file: Annotated[UploadFile, File(description="Картинка до 2 МБ")],
) -> UserRead:
    """Принимает картинку, проверяет её и ставит аватаром.

    Обрезка в квадрат и уменьшение делаются в браузере до отправки: сервер
    получает уже готовый кадр и проверяет его как любое чужое вложение —
    типом, сигнатурой формата, размером и гардрейлом содержимого.
    """
    data = await read_bounded(file, AVATAR_MAX_BYTES)
    await quota.reserve(user.id, len(data))
    url = await MediaService().upload_avatar(
        data,
        file.content_type or "application/octet-stream",
    )
    return await service.set_avatar(user, url)


@router.delete("/me/avatar", summary="Убрать аватар", dependencies=[WriteRateLimit])
async def delete_avatar(service: ServiceDep, user: CurrentUserDep) -> UserRead:
    """Убирает аватар: вместо картинки снова инициалы. Идемпотентно."""
    return await service.clear_avatar(user)


@router.post(
    "/me/email",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Начать смену почты",
    dependencies=[AuthRateLimit],
)
async def start_email_change(
    payload: EmailChangeStart,
    service: EmailDep,
    user: CurrentUserDep,
    ctx: ContextDep,
) -> PendingEmailChange:
    """Отправляет код на новый адрес и предупреждение — на прежний.

    Лимит здесь тот же, что у входа: ручка сверяет пароль и отправляет письма
    на указанный адрес, то есть годится и для перебора, и для рассылки.
    """
    return await service.start(user, payload, ctx)


@router.post(
    "/me/email/resend",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Отправить код ещё раз",
    dependencies=[AuthRateLimit],
)
async def resend_email_change(service: EmailDep, user: CurrentUserDep) -> PendingEmailChange:
    """Повторяет письмо с кодом по начатой заявке."""
    return await service.resend(user)


@router.post("/me/email/confirm", summary="Подтвердить новую почту", dependencies=[AuthRateLimit])
async def confirm_email_change(
    payload: EmailChangeConfirm,
    emails: EmailDep,
    service: ServiceDep,
    user: CurrentUserDep,
) -> UserRead:
    """Меняет адрес аккаунта на подтверждённый кодом."""
    return await service.profile(await emails.confirm(user, payload.code))


@router.delete(
    "/me/email",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Отменить смену почты",
)
async def cancel_email_change(service: EmailDep, user: CurrentUserDep) -> None:
    """Отменяет начатую смену адреса. Идемпотентно."""
    await service.cancel(user)


@router.post(
    "/me/confirm-code",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Код подтверждения действия",
    dependencies=[AuthRateLimit],
)
async def request_confirm_code(
    payload: ConfirmCodeRequest,
    session: SessionDep,
    user: CurrentUserDep,
) -> dict[str, str]:
    """Отправляет код подтверждения критического действия на почту аккаунта.

    Нужен там, где пароля нет вовсе: аккаунт, заведённый ссылкой из письма,
    подтверждает смену почты и удаление кодом на свой же адрес. Аккаунту с
    паролем ручка отвечает отказом — ему подтверждать нечем, кроме пароля, и
    второй способ только ослабил бы первый.

    Назначение указывается явно и попадает в письмо. «Код подтверждения» без
    объяснения, что именно им подтвердят, — это ровно то письмо, по которому
    человека уговаривают продиктовать шесть цифр по телефону.
    """
    return {"status": await LoginCodes(session).send_for_action(user, payload.purpose)}


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить аккаунт",
    dependencies=[AuthRateLimit],
)
async def delete_me(
    payload: AccountDelete,
    response: Response,
    service: ServiceDep,
    user: CurrentUserDep,
) -> None:
    """Удаляет аккаунт текущего пользователя без возможности восстановления.

    Лимит здесь тот же, что у входа: ручка сверяет пароль, и без счётчика
    попыток она стала бы вторым, никем не охраняемым местом для перебора.

    Cookie гасятся здесь же. Refresh-токены уходят вместе с аккаунтом, но
    access живёт в браузере ещё четверть часа, и без этого читатель остался бы
    с ключом от двери, за которой ничего нет.
    """
    await service.delete_account(user, payload)
    clear_auth_cookies(response)


@router.post(
    "/digest/unsubscribe",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Отписаться от дайджеста",
    dependencies=[AuthRateLimit],
)
async def unsubscribe_digest(
    payload: DigestUnsubscribe,
    session: SessionDep,
    ctx: ContextDep,
) -> None:
    """Отзывает согласие на письма по подписанной ссылке из письма.

    Входа не требует намеренно: ссылка подписана, действует на один аккаунт и
    гасит ровно одно согласие. Требовать вход здесь значило бы сделать
    «отписаться» длиннее, чем «пожаловаться на спам», — а второе выключает
    заодно и письма подтверждения адреса.
    """
    await digest.unsubscribe(session, payload.token, ip=ctx.ip_address)


@router.get("/authors/{slug}", summary="Страница автора")
async def get_author(slug: SlugPath, service: ServiceDep, ctx: ContextDep) -> AuthorProfile:
    """Публичный профиль автора со счётчиками материалов и просмотров."""
    return await service.author_by_slug(slug, ctx.locale)
