"""Админка платежей: товары правит редакция, деньги видит и возвращает администратор.

Разделение прав по смыслу: витрина — это редакционная работа (что
продаётся, у какой статьи, по какой цене), а журнал платежей содержит почту
плательщиков и кнопку возврата денег — это уже финансы.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile, status

from app.core.deps import AdminUserDep, EditorUserDep, SessionDep, StaffUserDep
from app.features.payments import admin_payments, refunds
from app.features.payments.admin_products import ProductAdminService
from app.features.payments.admin_schemas import (
    PaymentDetail,
    PaymentPage,
    PaymentSummary,
    ProductAdmin,
    ProductPostsIn,
    ProductUpdate,
    ProductWrite,
    RefundIn,
)
from app.features.payments.enums import PaymentKind, PaymentStatus
from app.features.payments.reconcile import sync_one

admin_router = APIRouter(prefix="/admin/shop", tags=["admin"])


def get_products(session: SessionDep) -> ProductAdminService:
    """Зависимость: сервис витрины на сессии запроса."""
    return ProductAdminService(session)


ProductsDep = Annotated[ProductAdminService, Depends(get_products)]


@admin_router.get("/products", summary="Все товары")
async def list_products(service: ProductsDep, _: StaffUserDep) -> list[ProductAdmin]:
    """Товары со статьями и числом продаж."""
    return await service.all()


@admin_router.post("/products", status_code=status.HTTP_201_CREATED, summary="Новый товар")
async def create_product(
    payload: ProductWrite, service: ProductsDep, _: EditorUserDep
) -> ProductAdmin:
    """Заводит товар выключенным: продажа включается после загрузки файла."""
    return await service.create(payload)


@admin_router.patch("/products/{product_id}", summary="Правка товара")
async def update_product(
    product_id: UUID,
    payload: ProductUpdate,
    service: ProductsDep,
    _: EditorUserDep,
) -> ProductAdmin:
    """Меняет присланные поля товара."""
    return await service.update(product_id, payload)


@admin_router.put("/products/{product_id}/posts", summary="Статьи товара")
async def set_product_posts(
    product_id: UUID,
    payload: ProductPostsIn,
    service: ProductsDep,
    _: EditorUserDep,
) -> ProductAdmin:
    """Заменяет набор статей, в конце которых показан товар."""
    return await service.set_posts(product_id, payload)


@admin_router.delete(
    "/products/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить товар",
)
async def delete_product(product_id: UUID, service: ProductsDep, _: EditorUserDep) -> None:
    """Удаляет товар без единого платежа вместе с файлом."""
    await service.delete(product_id)


# Загрузка живёт под своим префиксом `/uploads/`: только ему Caddy и
# middleware дают потолок тела больше мегабайта, и совпадение по префиксу
# однозначно, в отличие от шаблона с идентификатором посередине пути.
@admin_router.post("/uploads/{product_id}", summary="Файл товара")
async def upload_product_file(
    product_id: UUID,
    file: Annotated[UploadFile, File()],
    service: ProductsDep,
    _: EditorUserDep,
) -> ProductAdmin:
    """Загружает файл в закрытую корзину; прежний файл заменяется."""
    return await service.attach_file(product_id, file)


@admin_router.get("/payments", summary="Журнал платежей")
async def list_payments(
    session: SessionDep,
    _: AdminUserDep,
    kind: PaymentKind | None = None,
    payment_status: Annotated[PaymentStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
) -> PaymentPage:
    """Платежи с фильтром по виду и состоянию."""
    return await admin_payments.payment_page(session, kind=kind, status=payment_status, page=page)


@admin_router.get("/payments/summary", summary="Финансовая сводка")
async def payments_summary(session: SessionDep, _: AdminUserDep) -> PaymentSummary:
    """Пожертвования и покупки раздельно: итоги и помесячно за год."""
    return await admin_payments.summary(session)


@admin_router.get("/payments/{payment_id}", summary="Платёж")
async def payment_detail(payment_id: UUID, session: SessionDep, _: AdminUserDep) -> PaymentDetail:
    """Платёж и журнал всех сведений банка о нём."""
    return await admin_payments.payment_detail(session, payment_id)


@admin_router.post("/payments/{payment_id}/sync", summary="Сверить с банком")
async def sync_payment(payment_id: UUID, session: SessionDep, _: AdminUserDep) -> PaymentDetail:
    """Спрашивает банк о платеже сейчас, не дожидаясь задачи сверки."""
    await sync_one(session, payment_id)
    return await admin_payments.payment_detail(session, payment_id)


@admin_router.post("/payments/{payment_id}/refund", summary="Вернуть деньги")
async def refund_payment(
    payment_id: UUID,
    payload: RefundIn,
    session: SessionDep,
    admin: AdminUserDep,
) -> PaymentDetail:
    """Полный или частичный возврат через банк."""
    await refunds.refund(session, payment_id, payload.amount, actor_id=admin.id)
    return await admin_payments.payment_detail(session, payment_id)


__all__ = ["admin_router"]
