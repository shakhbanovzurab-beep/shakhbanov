"""Публичные эндпоинты платежей: форма, покупка, статус, кабинет, уведомления банка."""

from typing import Annotated, Any, Final
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Path, Query, Request, status
from fastapi.responses import PlainTextResponse, RedirectResponse

from app.core.config import settings
from app.core.deps import CurrentUserDep, OptionalUserDep, SessionDep
from app.core.errors import DomainError, NotFoundError
from app.core.net import client_ip
from app.core.ratelimit import ReadRateLimit, WriteRateLimit
from app.features.payments import downloads, notifications, shop
from app.features.payments.aftermath import follow_up
from app.features.payments.checkout import Checkout
from app.features.payments.config import payment_settings
from app.features.payments.schemas import (
    CheckoutOut,
    DonationIn,
    HistoryItem,
    OwnedOut,
    PaymentsConfig,
    PaymentStatusOut,
    ProductCard,
    PurchaseIn,
    PurchaseOut,
)
from app.features.payments.status import payment_status
from app.features.payments.tbank.receipt import receipts_enabled
from app.shared.context import ContextDep

router = APIRouter(prefix="/payments", tags=["payments"])

# Суммы-подсказки формы, ₽. Живут на сервере, чтобы форма и пределы суммы
# менялись одним выпуском бэкенда, а не двумя.
PRESETS_RUB: Final = (300, 500, 1000, 3000)
_OWNED_LIMIT: Final = 20

IdempotencyKey = Annotated[
    str | None,
    Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_-]{8,80}$"),
]


class _BadNotificationError(DomainError):
    code = "bad_notification"


def get_checkout(session: SessionDep) -> Checkout:
    """Зависимость: оформление платежа на сессии запроса."""
    return Checkout(session)


CheckoutDep = Annotated[Checkout, Depends(get_checkout)]


@router.get("/config", summary="Настройки формы оплаты")
async def payments_config() -> PaymentsConfig:
    """Включены ли платежи, пределы суммы и нужна ли почта для чека."""
    return PaymentsConfig(
        enabled=payment_settings.accepting,
        demo=payment_settings.is_demo,
        donation_min_rub=payment_settings.donation_min_rub,
        donation_max_rub=payment_settings.donation_max_rub,
        presets_rub=list(PRESETS_RUB),
        email_required=receipts_enabled(),
    )


@router.post(
    "/donations",
    status_code=status.HTTP_201_CREATED,
    summary="Пожертвование",
    dependencies=[WriteRateLimit],
)
async def donate(
    form: DonationIn,
    checkout: CheckoutDep,
    user: OptionalUserDep,
    ctx: ContextDep,
    key: IdempotencyKey = None,
) -> CheckoutOut:
    """Заводит пожертвование и возвращает ссылку на форму банка."""
    return await checkout.donate(form, user, ctx.locale, key)


@router.post(
    "/purchases",
    status_code=status.HTTP_201_CREATED,
    summary="Покупка материала",
    dependencies=[WriteRateLimit],
)
async def purchase(
    form: PurchaseIn,
    checkout: CheckoutDep,
    user: CurrentUserDep,
    ctx: ContextDep,
    key: IdempotencyKey = None,
) -> CheckoutOut:
    """Заводит покупку. Повтор без ключа отдаёт ещё живую ссылку."""
    return await checkout.purchase(form, user, ctx.locale, key)


@router.get("/posts/{post_id}/products", summary="Материалы статьи", dependencies=[ReadRateLimit])
async def post_products(post_id: UUID, session: SessionDep, ctx: ContextDep) -> list[ProductCard]:
    """Что продаётся в конце статьи. Пусто, пока приём платежей выключен."""
    if not payment_settings.accepting:
        return []
    return await shop.products_for_post(session, post_id, ctx.locale)


@router.get("/owned", summary="Что из показанного уже куплено", dependencies=[ReadRateLimit])
async def owned(
    session: SessionDep,
    user: CurrentUserDep,
    ids: Annotated[list[UUID], Query(max_length=_OWNED_LIMIT)],
) -> OwnedOut:
    """Подменяет кнопку «Купить» на «Скачать» у купленного."""
    return OwnedOut(product_ids=await shop.owned_among(session, user.id, ids))


@router.get("/me/purchases", summary="Мои покупки", dependencies=[ReadRateLimit])
async def my_purchases(
    session: SessionDep, user: CurrentUserDep, ctx: ContextDep
) -> list[PurchaseOut]:
    """Купленные материалы — вместе с отозванными возвратом."""
    return await shop.my_purchases(session, user.id, ctx.locale)


@router.get("/me/history", summary="История платежей", dependencies=[ReadRateLimit])
async def my_history(session: SessionDep, user: CurrentUserDep) -> list[HistoryItem]:
    """Пожертвования и покупки читателя, свежие сверху."""
    return await shop.my_history(session, user.id)


@router.get(
    "/me/purchases/{purchase_id}/download",
    summary="Скачать из кабинета",
    dependencies=[ReadRateLimit],
)
async def download_own(
    purchase_id: UUID, session: SessionDep, user: CurrentUserDep
) -> RedirectResponse:
    """Перенаправляет на подписанную ссылку хранилища, живущую минуты."""
    url = await downloads.issue(session, purchase_id, user.id)
    return RedirectResponse(url, status_code=status.HTTP_302_FOUND)


@router.get(
    "/downloads/{token}", summary="Скачать по ссылке из письма", dependencies=[ReadRateLimit]
)
async def download_by_link(
    token: Annotated[str, Path(max_length=200)],
    session: SessionDep,
) -> RedirectResponse:
    """Ссылка из письма. Истёкшая ведёт в кабинет, а не в голую ошибку."""
    purchase_id = downloads.read_link(token)
    expired = f"{settings.site_url.rstrip('/')}/account?tab=purchases&link=expired"
    if purchase_id is None:
        return RedirectResponse(expired, status_code=status.HTTP_302_FOUND)
    try:
        url = await downloads.issue(session, purchase_id, None)
    except NotFoundError:
        return RedirectResponse(expired, status_code=status.HTTP_302_FOUND)
    return RedirectResponse(url, status_code=status.HTTP_302_FOUND)


@router.post(
    "/tbank/notifications",
    summary="Уведомление Т-Банка",
    response_class=PlainTextResponse,
    include_in_schema=False,
)
async def tbank_notification(request: Request, session: SessionDep) -> PlainTextResponse:
    """Принимает уведомление банка. «OK» — знак, что повторять не нужно."""
    try:
        body: Any = await request.json()
    except ValueError as exc:
        raise _BadNotificationError("Тело не JSON") from exc
    if not isinstance(body, dict):
        raise _BadNotificationError("Тело не объект")
    effects = await notifications.process(session, body, client_ip(request))
    await follow_up(session, effects)
    return PlainTextResponse("OK")


@router.get("/{payment_id}", summary="Судьба платежа", dependencies=[ReadRateLimit])
async def get_payment(
    payment_id: UUID,
    session: SessionDep,
    user: OptionalUserDep,
    ctx: ContextDep,
) -> PaymentStatusOut:
    """Для страницы результата: состояние, сумма, что куплено."""
    return await payment_status(session, payment_id, user, ctx.locale)


__all__ = ["router"]
