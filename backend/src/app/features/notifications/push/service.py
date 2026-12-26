"""Подписки устройств: оформить, обновить, отменить, проверить."""

from typing import Final
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import cache
from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError, RateLimitedError
from app.core.logging import get_logger
from app.features.notifications.push.devices import (
    Device,
    device_label,
    endpoint_hash,
    open_sealed,
)
from app.features.notifications.push.keys import is_enabled
from app.features.notifications.push.message import probe_message
from app.features.notifications.push.models import PushSubscription
from app.features.notifications.push.schemas import PushDeviceRead, PushState, SubscriptionIn
from app.features.notifications.push.sender import Outcome, new_client, send
from app.features.users.models import User

log = get_logger(__name__)

# Сколько устройств держит один читатель. Телефон, планшет, два ноутбука и
# рабочий компьютер — с запасом; сверх предела уходит самое давнее, а не
# отказывает новое: читатель, подписывающий телефон, хочет, чтобы
# заработал именно телефон.
MAX_DEVICES: Final = 10
# Пауза между проверочными сообщениями одного читателя.
TEST_COOLDOWN_SECONDS: Final = 30


class PushService:
    """Подписки читателя на push."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def state(self, user: User, endpoint: str | None) -> PushState:
        """Настроен ли push и какие устройства читателя подписаны."""
        devices = (
            await self._session.scalars(
                select(PushSubscription)
                .where(
                    PushSubscription.user_id == user.id,
                    PushSubscription.token_version == user.token_version,
                )
                .order_by(PushSubscription.created_at.desc()),
            )
        ).all()
        mine = endpoint_hash(endpoint) if endpoint else None
        return PushState(
            enabled=is_enabled(),
            public_key=settings.vapid_public_key if is_enabled() else None,
            devices=[PushDeviceRead.model_validate(device) for device in devices],
            this_device=any(device.endpoint_hash == mine for device in devices),
        )

    async def subscribe(self, user: User, incoming: SubscriptionIn, agent: str | None) -> PushState:
        """Оформляет подписку браузера или обновляет уже известную.

        Адрес уникален: тот же браузер, вошедший под другим аккаунтом,
        переходит к нему, и прежний владелец на этом устройстве больше не
        получает ничего — иначе общий компьютер показывал бы одному читателю
        ответы другому.
        """
        self._ensure_enabled()
        device = Device(incoming.endpoint, incoming.keys.p256dh, incoming.keys.auth)
        values = {
            "user_id": user.id,
            "sealed": device.sealed(),
            "device_label": device_label(agent),
            "token_version": user.token_version,
            "failures": 0,
        }
        await self._session.execute(
            pg_insert(PushSubscription)
            .values(
                id=func.gen_random_uuid(), endpoint_hash=endpoint_hash(device.endpoint), **values
            )
            .on_conflict_do_update(
                index_elements=[PushSubscription.endpoint_hash],
                set_={**values, "updated_at": func.now()},
            ),
        )
        await self._trim(user.id)
        await self._session.commit()
        log.info("push_subscribed", user_id=str(user.id))
        return await self.state(user, device.endpoint)

    async def renew(self, old_endpoint: str, incoming: SubscriptionIn) -> None:
        """Переносит подписку на новый адрес, выданный браузером взамен прежнего.

        Сервис-воркер сообщает о смене подписки сам, часто без открытой
        вкладки и с истёкшей сессией. Доказательство права — знание прежнего
        адреса: его знают только этот браузер и мы.
        """
        self._ensure_enabled()
        current = await self._session.scalar(
            select(PushSubscription).where(
                PushSubscription.endpoint_hash == endpoint_hash(old_endpoint),
            ),
        )
        if current is None:
            raise NotFoundError("Прежняя подписка не найдена")
        fresh = endpoint_hash(incoming.endpoint)
        if fresh != current.endpoint_hash:
            await self._session.execute(
                delete(PushSubscription).where(PushSubscription.endpoint_hash == fresh),
            )
        current.endpoint_hash = fresh
        current.sealed = Device(
            incoming.endpoint,
            incoming.keys.p256dh,
            incoming.keys.auth,
        ).sealed()
        current.failures = 0
        await self._session.commit()

    async def unsubscribe(self, user: User, endpoint: str) -> PushState:
        """Отписывает браузер читателя. Идемпотентно."""
        await self._session.execute(
            delete(PushSubscription).where(
                PushSubscription.user_id == user.id,
                PushSubscription.endpoint_hash == endpoint_hash(endpoint),
            ),
        )
        await self._session.commit()
        return await self.state(user, None)

    async def remove_device(self, user: User, device_id: UUID | None) -> PushState:
        """Отписывает одно устройство из списка или, без номера, все разом."""
        stmt = delete(PushSubscription).where(PushSubscription.user_id == user.id)
        if device_id is not None:
            stmt = stmt.where(PushSubscription.id == device_id)
        await self._session.execute(stmt)
        await self._session.commit()
        return await self.state(user, None)

    async def send_test(self, user: User, endpoint: str) -> None:
        """Проверочное сообщение на этот браузер — сразу, мимо очереди.

        Мимо очереди намеренно: читатель нажал кнопку и смотрит на экран, и
        ответ «служба приняла» или «служба отказала» нужен ему сейчас, а не
        через минуту обхода.
        """
        self._ensure_enabled()
        row = await self._session.scalar(
            select(PushSubscription).where(
                PushSubscription.user_id == user.id,
                PushSubscription.endpoint_hash == endpoint_hash(endpoint),
            ),
        )
        device = open_sealed(row.sealed) if row is not None else None
        if row is None or device is None:
            raise NotFoundError("Это устройство не подписано")
        if not await cache.client().set(
            f"push:test:{user.id}",
            "1",
            nx=True,
            ex=TEST_COOLDOWN_SECONDS,
        ):
            raise RateLimitedError.after(TEST_COOLDOWN_SECONDS, "Проверка уже отправлена")
        async with new_client() as client:
            result = await send(client, device.endpoint, device.keys, probe_message(user.locale))
        if result.outcome is Outcome.GONE:
            await self._session.delete(row)
            await self._session.commit()
        if result.outcome is not Outcome.SENT:
            log.warning("push_test_failed", detail=result.detail)
            raise ConflictError(
                "Служба доставки не приняла сообщение. Подпишите устройство заново.",
                code="push_rejected",
            )

    async def _trim(self, user_id: UUID) -> None:
        """Оставляет читателю не больше `MAX_DEVICES` самых свежих устройств."""
        keep = (
            select(PushSubscription.id)
            .where(PushSubscription.user_id == user_id)
            .order_by(PushSubscription.updated_at.desc())
            .limit(MAX_DEVICES)
        )
        await self._session.execute(
            delete(PushSubscription).where(
                PushSubscription.user_id == user_id,
                PushSubscription.id.not_in(keep.scalar_subquery()),
            ),
        )

    @staticmethod
    def _ensure_enabled() -> None:
        """Без ключей VAPID подписка бессмысленна: отправлять нечем."""
        if not is_enabled():
            raise ConflictError("Push не настроен на сервере", code="push_disabled")
