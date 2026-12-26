"""Товары в админке: создание, правка, привязка к статьям, файл, удаление."""

from collections import defaultdict
from typing import Final
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.features.payments import storage
from app.features.payments.admin_schemas import (
    PostLink,
    ProductAdmin,
    ProductPostsIn,
    ProductUpdate,
    ProductWrite,
)
from app.features.payments.errors import InvalidPaymentError
from app.features.payments.models import Payment
from app.features.payments.shop_models import Product, ProductPost, Purchase
from app.features.posts.models import Post, PostTranslation
from app.shared.enums import Locale
from app.shared.revalidate import revalidate_frontend

log = get_logger(__name__)

# Блоки товаров в статьях кэшируются фронтендом под этим тегом.
CACHE_TAG: Final = "products"


class ProductAdminService:
    """Витрина материалов глазами редакции."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def all(self) -> list[ProductAdmin]:
        """Все товары с их статьями и числом действующих продаж."""
        products = (
            await self._session.scalars(select(Product).order_by(Product.created_at.desc()))
        ).all()
        links = await self._links([product.id for product in products])
        sold = dict(
            (
                await self._session.execute(
                    select(Purchase.product_id, func.count())
                    .where(Purchase.revoked_at.is_(None))
                    .group_by(Purchase.product_id),
                )
            )
            .tuples()
            .all(),
        )
        return [
            self._render(product, links[product.id], sold.get(product.id, 0))
            for product in products
        ]

    async def one(self, product_id: UUID) -> ProductAdmin:
        """Один товар в том же виде, что и в списке."""
        product = await self._get(product_id)
        # `updated_at` выставляет база при правке: после коммита его нужно
        # перечитать, иначе сериализация полезет за ним без await.
        await self._session.refresh(product)
        links = await self._links([product.id])
        sold = await self._session.scalar(
            select(func.count()).where(
                Purchase.product_id == product.id,
                Purchase.revoked_at.is_(None),
            ),
        )
        return self._render(product, links[product.id], sold or 0)

    async def create(self, payload: ProductWrite) -> ProductAdmin:
        """Заводит товар. Включить продажу без файла нельзя."""
        if payload.is_active:
            raise InvalidPaymentError("Сначала загрузите файл, потом включайте продажу")
        await self._require_free_slug(payload.slug, None)
        product = Product(**payload.model_dump())
        self._session.add(product)
        await self._flush(payload.slug)
        await self._session.commit()
        await self._forget(f"create:{product.slug}")
        return await self.one(product.id)

    async def update(self, product_id: UUID, payload: ProductUpdate) -> ProductAdmin:
        """Меняет присланные поля. Цена меняется только для новых платежей."""
        product = await self._get(product_id)
        # Английские поля можно очистить, остальные — только заменить.
        fields = {
            key: value
            for key, value in payload.model_dump(exclude_unset=True).items()
            if key in {"title_en", "summary_en"} or value is not None
        }
        # Проверка до изменения: отказ не должен оставить в сессии
        # наполовину правленый товар.
        if fields.get("is_active", product.is_active) and product.file_key is None:
            raise InvalidPaymentError("Сначала загрузите файл, потом включайте продажу")
        if "slug" in fields:
            await self._require_free_slug(fields["slug"], product.id)
        for key, value in fields.items():
            setattr(product, key, value)
        await self._flush(product.slug)
        await self._session.commit()
        await self._forget(f"update:{product.slug}")
        return await self.one(product.id)

    async def set_posts(self, product_id: UUID, payload: ProductPostsIn) -> ProductAdmin:
        """Заменяет набор статей товара целиком."""
        product = await self._get(product_id)
        slugs = list(dict.fromkeys(payload.post_slugs))
        found = dict(
            (await self._session.execute(select(Post.slug, Post.id).where(Post.slug.in_(slugs))))
            .tuples()
            .all(),
        )
        missing = [slug for slug in slugs if slug not in found]
        if missing:
            raise InvalidPaymentError(f"Нет статей с адресами: {', '.join(missing)}")
        await self._session.execute(delete(ProductPost).where(ProductPost.product_id == product.id))
        self._session.add_all(
            ProductPost(product_id=product.id, post_id=found[slug], position=index)
            for index, slug in enumerate(slugs)
        )
        await self._session.commit()
        await self._forget(f"posts:{product.slug}")
        return await self.one(product.id)

    async def attach_file(self, product_id: UUID, upload: UploadFile) -> ProductAdmin:
        """Загружает файл товара; прежний удаляется после записи нового."""
        product = await self._get(product_id)
        stored = await storage.store_product_file(product.id, upload)
        previous = product.file_key
        product.file_key = stored.key
        product.file_name = stored.name
        product.file_size = stored.size
        product.file_content_type = stored.content_type
        product.file_sha256 = stored.sha256
        await self._session.commit()
        if previous and previous != stored.key:
            await storage.delete_file(previous)
        await self._forget(f"file:{product.slug}")
        return await self.one(product.id)

    async def delete(self, product_id: UUID) -> None:
        """Удаляет товар, у которого ещё не было ни одного платежа."""
        product = await self._get(product_id)
        paid = await self._session.scalar(
            select(func.count()).where(Payment.product_id == product.id)
        )
        if paid:
            raise ConflictError(
                "По товару уже были платежи — его можно только снять с продажи",
                code="product_has_payments",
            )
        key = product.file_key
        await self._session.delete(product)
        await self._session.commit()
        if key:
            await storage.delete_file(key)
        await self._forget(f"delete:{product.slug}")

    async def _get(self, product_id: UUID) -> Product:
        product = await self._session.get(Product, product_id)
        if product is None:
            raise NotFoundError("Товар не найден")
        return product

    async def _links(self, product_ids: list[UUID]) -> defaultdict[UUID, list[PostLink]]:
        rows = await self._session.execute(
            select(ProductPost.product_id, Post.id, Post.slug, PostTranslation.title)
            .join(Post, Post.id == ProductPost.post_id)
            .join(
                PostTranslation,
                (PostTranslation.post_id == Post.id) & (PostTranslation.locale == Locale.RU),
            )
            .where(ProductPost.product_id.in_(product_ids))
            .order_by(ProductPost.position),
        )
        links: defaultdict[UUID, list[PostLink]] = defaultdict(list)
        for product_id, post_id, slug, title in rows.tuples():
            links[product_id].append(PostLink(id=post_id, slug=slug, title=title))
        return links

    @staticmethod
    def _render(product: Product, links: list[PostLink], sold: int) -> ProductAdmin:
        view = ProductAdmin.model_validate(product)
        return view.model_copy(update={"posts": links, "sold": sold})

    async def _require_free_slug(self, slug: str, own_id: UUID | None) -> None:
        """Адрес свободен — проверка до записи; savepoint ниже ловит гонку."""
        taken = await self._session.scalar(select(Product.id).where(Product.slug == slug))
        if taken is not None and taken != own_id:
            raise ConflictError(f"Адрес «{slug}» уже занят", code="slug_taken")

    async def _flush(self, slug: str) -> None:
        try:
            async with self._session.begin_nested():
                await self._session.flush()
        except IntegrityError as error:
            raise ConflictError(f"Адрес «{slug}» уже занят", code="slug_taken") from error

    @staticmethod
    async def _forget(reason: str) -> None:
        await revalidate_frontend((CACHE_TAG,), (), reason=f"product:{reason}")
