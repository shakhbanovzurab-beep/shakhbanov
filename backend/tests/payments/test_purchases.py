"""Покупка материала: ничего до оплаты, доступ после, скачивание, повторы, возврат."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.payments import downloads
from app.features.payments.enums import PaymentStatus
from app.features.payments.models import Payment
from app.features.payments.shop_models import Product, Purchase
from app.models import Post, User
from tests.conftest import OUTBOX, as_user
from tests.payments.conftest import FakeBank, notify

BUY = "/api/v1/payments/purchases"


async def _buy(client: AsyncClient, headers: dict[str, str], product: Product) -> dict[str, str]:
    response = await client.post(
        BUY,
        json={"product_id": str(product.id), "post_slug": "lineynaya-regressiya"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body: dict[str, str] = response.json()
    return body


async def test_article_shows_its_products(
    client: AsyncClient,
    bank: FakeBank,
    article: Post,
    product: Product,
) -> None:
    del bank
    cards = (await client.get(f"/api/v1/payments/posts/{article.id}/products")).json()
    assert [card["slug"] for card in cards] == [product.slug]
    assert cards[0]["price"] == 49_000
    english = await client.get(f"/api/v1/payments/posts/{article.id}/products?locale=en")
    assert english.json() == []


async def test_guest_cannot_buy(client: AsyncClient, bank: FakeBank, product: Product) -> None:
    response = await client.post(BUY, json={"product_id": str(product.id)})
    assert response.status_code == 401
    assert bank.calls == []


async def test_nothing_is_given_before_payment_confirmation(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
    product: Product,
    buyer_headers: dict[str, str],
) -> None:
    """Ни права, ни ссылки до CONFIRMED — даже после AUTHORIZED."""
    out = await _buy(client, buyer_headers, product)
    await notify(client, bank.notification(out["payment_id"], "AUTHORIZED"))
    assert await session.scalar(select(func.count()).select_from(Purchase)) == 0
    owned = await client.get(f"/api/v1/payments/owned?ids={product.id}", headers=buyer_headers)
    assert owned.json()["product_ids"] == []
    state = (
        await client.get(f"/api/v1/payments/{out['payment_id']}", headers=buyer_headers)
    ).json()
    assert state["status"] == "authorized"
    assert state["purchase_id"] is None
    assert (await client.get("/api/v1/payments/me/purchases", headers=buyer_headers)).json() == []


async def test_confirmed_payment_grants_access_and_sends_the_link(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
    product: Product,
    reader: User,
    buyer_headers: dict[str, str],
) -> None:
    out = await _buy(client, buyer_headers, product)
    assert bank.methods("Init")[0]["Amount"] == 49_000
    await notify(client, bank.notification(out["payment_id"], "CONFIRMED"))

    purchase = await session.scalar(select(Purchase))
    assert purchase is not None
    assert purchase.user_id == reader.id
    state = (
        await client.get(f"/api/v1/payments/{out['payment_id']}", headers=buyer_headers)
    ).json()
    assert state["status"] == "paid"
    assert state["purchase_id"] == str(purchase.id)
    stranger = (await client.get(f"/api/v1/payments/{out['payment_id']}")).json()
    assert stranger["purchase_id"] is None

    letter = next(mail for mail in OUTBOX if mail["to"] == reader.email)
    assert "/api/v1/payments/downloads/" in letter["text"]

    download = await client.get(
        f"/api/v1/payments/me/purchases/{purchase.id}/download",
        headers=buyer_headers,
    )
    assert download.status_code == 302
    assert download.headers["location"].startswith("https://s3.test/private/products/")
    await session.refresh(purchase)
    assert purchase.download_count == 1


async def test_email_link_works_and_forgeries_lead_to_the_cabinet(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
    product: Product,
    buyer_headers: dict[str, str],
) -> None:
    out = await _buy(client, buyer_headers, product)
    await notify(client, bank.notification(out["payment_id"], "CONFIRMED"))
    purchase = await session.scalar(select(Purchase))
    assert purchase is not None

    token = downloads.sign_link(purchase.id)
    good = await client.get(f"/api/v1/payments/downloads/{token}")
    assert good.status_code == 302
    assert good.headers["location"].startswith("https://s3.test/")

    expired = downloads.sign_link(purchase.id, now=datetime.now(UTC) - timedelta(days=30))
    forged = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    for bad in (expired, forged, "garbage"):
        response = await client.get(f"/api/v1/payments/downloads/{bad}")
        assert response.status_code == 302
        assert "link=expired" in response.headers["location"]


async def test_someone_elses_purchase_cannot_be_downloaded(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
    product: Product,
    buyer_headers: dict[str, str],
    author: User,
) -> None:
    out = await _buy(client, buyer_headers, product)
    await notify(client, bank.notification(out["payment_id"], "CONFIRMED"))
    purchase = await session.scalar(select(Purchase))
    assert purchase is not None
    response = await client.get(
        f"/api/v1/payments/me/purchases/{purchase.id}/download",
        headers=as_user(author),
    )
    assert response.status_code == 404


async def test_repeat_click_reuses_the_link_and_owned_is_not_sold_twice(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
    product: Product,
    buyer_headers: dict[str, str],
) -> None:
    first = await _buy(client, buyer_headers, product)
    again = await _buy(client, buyer_headers, product)
    assert again["payment_id"] == first["payment_id"]
    assert len(bank.methods("Init")) == 1

    await notify(client, bank.notification(first["payment_id"], "CONFIRMED"))
    third = await client.post(BUY, json={"product_id": str(product.id)}, headers=buyer_headers)
    assert third.status_code == 409
    assert third.json()["error"]["code"] == "already_purchased"
    assert await session.scalar(select(func.count()).select_from(Payment)) == 1


async def test_inactive_product_is_not_sold(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
    product: Product,
    buyer_headers: dict[str, str],
) -> None:
    product.is_active = False
    await session.commit()
    response = await client.post(BUY, json={"product_id": str(product.id)}, headers=buyer_headers)
    assert response.status_code == 404
    assert bank.calls == []


async def test_full_refund_revokes_and_partial_keeps_access(
    client: AsyncClient,
    session: AsyncSession,
    bank: FakeBank,
    product: Product,
    buyer_headers: dict[str, str],
    admin: User,
) -> None:
    out = await _buy(client, buyer_headers, product)
    await notify(client, bank.notification(out["payment_id"], "CONFIRMED"))
    refund = f"/api/v1/admin/shop/payments/{out['payment_id']}/refund"

    assert (
        await client.post(refund, json={"amount": 9_000}, headers=buyer_headers)
    ).status_code == 403
    partial = await client.post(refund, json={"amount": 9_000}, headers=as_user(admin))
    assert partial.status_code == 200, partial.text
    assert partial.json()["status"] == PaymentStatus.PARTIALLY_REFUNDED
    assert partial.json()["refunded_amount"] == 9_000
    assert (
        await session.scalar(
            select(func.count()).select_from(Purchase).where(Purchase.revoked_at.is_(None))
        )
        == 1
    )

    rest = await client.post(refund, json={}, headers=as_user(admin))
    assert rest.json()["status"] == PaymentStatus.REFUNDED
    assert rest.json()["refunded_amount"] == 49_000
    assert bank.methods("Cancel")[-1]["Amount"] == 40_000
    purchase = await session.scalar(select(Purchase))
    assert purchase is not None
    await session.refresh(purchase)
    assert purchase.revoked_at is not None
    download = await client.get(
        f"/api/v1/payments/me/purchases/{purchase.id}/download",
        headers=buyer_headers,
    )
    assert download.status_code == 404
    too_much = await client.post(refund, json={"amount": 1}, headers=as_user(admin))
    assert too_much.status_code == 409
