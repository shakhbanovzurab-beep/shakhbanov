"""Админка: права, товар без файла, загрузка, статьи, удаление, раздельная сводка."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.payments.shop_models import Product
from app.models import Post, User
from tests.conftest import as_user
from tests.payments.conftest import FakeBank, FakeStorage, notify

PRODUCTS = "/api/v1/admin/shop/products"
NEW = {
    "slug": "sql-templates",
    "kind": "template",
    "title_ru": "Шаблоны SQL-отчётов",
    "summary_ru": "Готовые запросы для когорт и воронок",
    "price": 99_000,
}


async def test_reader_cannot_touch_the_shop(client: AsyncClient, reader: User) -> None:
    assert (await client.get(PRODUCTS, headers=as_user(reader))).status_code == 403
    assert (await client.post(PRODUCTS, json=NEW, headers=as_user(reader))).status_code == 403
    payments = await client.get("/api/v1/admin/shop/payments", headers=as_user(reader))
    assert payments.status_code == 403


async def test_editor_manages_products_but_not_money(client: AsyncClient, editor: User) -> None:
    created = await client.post(PRODUCTS, json=NEW, headers=as_user(editor))
    assert created.status_code == 201, created.text
    assert created.json()["is_active"] is False
    money = await client.get("/api/v1/admin/shop/payments", headers=as_user(editor))
    assert money.status_code == 403


async def test_product_cannot_go_on_sale_without_a_file(
    client: AsyncClient,
    editor: User,
    files: FakeStorage,
    article: Post,
) -> None:
    headers = as_user(editor)
    assert (
        await client.post(PRODUCTS, json={**NEW, "is_active": True}, headers=headers)
    ).status_code == 422
    product_id = (await client.post(PRODUCTS, json=NEW, headers=headers)).json()["id"]
    activate = await client.patch(
        f"{PRODUCTS}/{product_id}", json={"is_active": True}, headers=headers
    )
    assert activate.status_code == 422

    upload = await client.post(
        f"/api/v1/admin/shop/uploads/{product_id}",
        files={"file": ("../../etc/отчёты.zip", b"PK\x03\x04data", "application/zip")},
        headers=headers,
    )
    assert upload.status_code == 200, upload.text
    stored = upload.json()
    assert stored["file_name"] == "отчёты.zip"
    assert stored["file_size"] == 8
    assert len(files.objects) == 1

    linked = await client.put(
        f"{PRODUCTS}/{product_id}/posts",
        json={"post_slugs": [article.slug]},
        headers=headers,
    )
    assert [post["slug"] for post in linked.json()["posts"]] == [article.slug]
    missing = await client.put(
        f"{PRODUCTS}/{product_id}/posts", json={"post_slugs": ["nope"]}, headers=headers
    )
    assert missing.status_code == 422

    on_sale = await client.patch(
        f"{PRODUCTS}/{product_id}", json={"is_active": True}, headers=headers
    )
    assert on_sale.json()["is_active"] is True


async def test_slug_is_unique(client: AsyncClient, editor: User) -> None:
    headers = as_user(editor)
    await client.post(PRODUCTS, json=NEW, headers=headers)
    again = await client.post(PRODUCTS, json=NEW, headers=headers)
    assert again.status_code == 409


async def test_sold_product_cannot_be_deleted(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
    product: Product,
    buyer_headers: dict[str, str],
    editor: User,
) -> None:
    out = (
        await client.post(
            "/api/v1/payments/purchases",
            json={"product_id": str(product.id)},
            headers=buyer_headers,
        )
    ).json()
    await notify(client, bank.notification(out["payment_id"], "CONFIRMED"))
    response = await client.delete(f"{PRODUCTS}/{product.id}", headers=as_user(editor))
    assert response.status_code == 409
    assert await session.get(Product, product.id) is not None


async def test_summary_keeps_donations_and_purchases_apart(
    client: AsyncClient,
    bank: FakeBank,
    product: Product,
    buyer_headers: dict[str, str],
    admin: User,
) -> None:
    donation = (await client.post("/api/v1/payments/donations", json={"amount_rub": 1000})).json()
    await notify(client, bank.notification(donation["payment_id"], "CONFIRMED"))
    purchase = (
        await client.post(
            "/api/v1/payments/purchases",
            json={"product_id": str(product.id)},
            headers=buyer_headers,
        )
    ).json()
    await notify(client, bank.notification(purchase["payment_id"], "CONFIRMED"))

    summary = (
        await client.get("/api/v1/admin/shop/payments/summary", headers=as_user(admin))
    ).json()
    totals = {row["kind"]: row for row in summary["totals"]}
    assert totals["donation"]["net"] == 100_000
    assert totals["purchase"]["net"] == 49_000
    assert {row["kind"] for row in summary["months"]} == {"donation", "purchase"}

    journal = await client.get(
        "/api/v1/admin/shop/payments?kind=purchase",
        headers=as_user(admin),
    )
    assert [row["id"] for row in journal.json()["items"]] == [purchase["payment_id"]]
    detail = await client.get(
        f"/api/v1/admin/shop/payments/{purchase['payment_id']}",
        headers=as_user(admin),
    )
    sources = [event["source"] for event in detail.json()["events"]]
    assert sources == ["init", "notification"]
