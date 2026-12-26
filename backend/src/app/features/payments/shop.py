"""Витрина и кабинет: что продаётся у статьи, что куплено, история платежей."""

from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.features.payments.errors import AlreadyPurchasedError
from app.features.payments.models import Payment
from app.features.payments.schemas import HistoryItem, ProductCard, PurchaseOut
from app.features.payments.shop_models import Product, ProductPost, Purchase
from app.shared.enums import Locale

# История в кабинете — последние платежи, а не весь архив: у читателя их
# единицы, и постраничность здесь была бы сложностью без пользы.
HISTORY_LIMIT: Final = 100


def product_title(product: Product, locale: Locale) -> str:
    """Название на языке читателя; без перевода — русское."""
    return (product.title_en if locale == Locale.EN else None) or product.title_ru


def product_card(product: Product, locale: Locale) -> ProductCard:
    """Карточка товара на языке читателя."""
    summary = (product.summary_en if locale == Locale.EN else None) or product.summary_ru
    return ProductCard(
        id=product.id,
        slug=product.slug,
        kind=product.kind,
        title=product_title(product, locale),
        summary=summary,
        price=product.price,
        file_name=product.file_name,
        file_size=product.file_size,
    )


async def sellable_product(session: AsyncSession, product_id: UUID) -> Product | None:
    """Товар, который можно купить прямо сейчас: включён и с файлом."""
    found: Product | None = await session.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.is_active.is_(True),
            Product.file_key.is_not(None),
        ),
    )
    return found


async def owns_product(
    session: AsyncSession,
    user_id: UUID,
    product_id: UUID,
    *,
    raise_if_owned: bool = False,
) -> bool:
    """Есть ли у читателя действующее право на материал."""
    owned = await session.scalar(
        select(Purchase.id).where(
            Purchase.user_id == user_id,
            Purchase.product_id == product_id,
            Purchase.revoked_at.is_(None),
        ),
    )
    if owned is not None and raise_if_owned:
        raise AlreadyPurchasedError("Этот материал уже куплен — он в кабинете, в «Покупках»")
    return owned is not None


async def products_for_post(
    session: AsyncSession,
    post_id: UUID,
    locale: Locale,
) -> list[ProductCard]:
    """Товары в конце статьи: включённые, с файлом, на языке статьи.

    Английская статья показывает только товары с английским названием:
    русская карточка под английским текстом — тот же ложный сигнал языка,
    что и русская статья под `/en` (T-60).
    """
    query = (
        select(Product)
        .join(ProductPost, ProductPost.product_id == Product.id)
        .where(
            ProductPost.post_id == post_id,
            Product.is_active.is_(True),
            Product.file_key.is_not(None),
        )
        .order_by(ProductPost.position, Product.title_ru)
    )
    if locale == Locale.EN:
        query = query.where(Product.title_en.is_not(None), Product.summary_en.is_not(None))
    products = (await session.scalars(query)).all()
    return [product_card(product, locale) for product in products]


async def owned_among(
    session: AsyncSession,
    user_id: UUID,
    product_ids: list[UUID],
) -> list[UUID]:
    """Какие из показанных товаров читатель уже купил."""
    if not product_ids:
        return []
    rows = await session.scalars(
        select(Purchase.product_id).where(
            Purchase.user_id == user_id,
            Purchase.product_id.in_(product_ids),
            Purchase.revoked_at.is_(None),
        ),
    )
    return list(rows.all())


async def my_purchases(session: AsyncSession, user_id: UUID, locale: Locale) -> list[PurchaseOut]:
    """Покупки читателя, свежие сверху, вместе с отозванными возвратом."""
    rows = (
        await session.execute(
            select(Purchase, Payment)
            .join(Payment, Payment.id == Purchase.payment_id)
            .options(joinedload(Purchase.product))
            .where(Purchase.user_id == user_id)
            .order_by(Purchase.created_at.desc()),
        )
    ).all()
    return [
        PurchaseOut(
            id=purchase.id,
            product=product_card(purchase.product, locale),
            amount=payment.amount,
            paid_at=payment.paid_at,
            revoked=purchase.revoked_at is not None,
            download_count=purchase.download_count,
        )
        for purchase, payment in rows
    ]


async def my_history(session: AsyncSession, user_id: UUID) -> list[HistoryItem]:
    """Платежи читателя обоих видов — включая несостоявшиеся."""
    payments = (
        await session.scalars(
            select(Payment)
            .where(Payment.user_id == user_id)
            .order_by(Payment.created_at.desc())
            .limit(HISTORY_LIMIT),
        )
    ).all()
    return [HistoryItem.model_validate(payment, from_attributes=True) for payment in payments]
