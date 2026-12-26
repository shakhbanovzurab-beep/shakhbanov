"""Подписка на еженедельное письмо с двойным подтверждением."""

import secrets
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.mail import deliver
from app.features.newsletter.emails import subscribe_letter
from app.features.newsletter.models import Subscriber
from app.shared.enums import Locale


class NewsletterService:
    """Подписка, подтверждение и отписка."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def subscribe(self, email: str, locale: Locale, source: str | None = None) -> Subscriber:
        """Заводит подписчика и отправляет письмо с подтверждением.

        Повторная подписка не создаёт дубликат и не раскрывает, что адрес уже
        был в базе: ответ эндпоинта одинаков в обоих случаях.

        Письмо действительно уходит. Прежде метод только писал строку в базу,
        а эндпоинт отвечал `{"status": "sent"}` — то есть сообщал читателю о
        письме, которого не было. Ни один адрес не подтверждался, и счётчик
        активных подписчиков навсегда оставался нулём.
        """
        normalized = email.strip().lower()
        existing = await self._session.scalar(
            select(Subscriber).where(func.lower(Subscriber.email) == normalized),
        )
        if existing is not None:
            if existing.unsubscribed_at is not None:
                existing.unsubscribed_at = None
            if not existing.is_confirmed:
                existing.confirm_token = secrets.token_urlsafe(32)
                await self._session.commit()
                await self._deliver_confirmation(existing)
                return existing
            await self._session.commit()
            return existing

        subscriber = Subscriber(
            email=normalized,
            locale=locale,
            source=source,
            unsubscribe_token=secrets.token_urlsafe(32),
            confirm_token=secrets.token_urlsafe(32),
        )
        self._session.add(subscriber)
        await self._session.commit()
        await self._deliver_confirmation(subscriber)
        return subscriber

    async def _deliver_confirmation(self, subscriber: Subscriber) -> None:
        """Отправляет письмо со ссылкой подтверждения и ссылкой отписки."""
        if subscriber.confirm_token is None:  # pragma: no cover — выставляется вызывающим
            return
        letter = subscribe_letter(
            subscriber.locale,
            confirm_token=subscriber.confirm_token,
            unsubscribe_token=subscriber.unsubscribe_token,
        )
        await deliver(
            to=subscriber.email,
            subject=letter.subject,
            text=letter.text,
            html=letter.html,
        )

    async def confirm(self, token: str) -> Subscriber:
        """Подтверждает адрес по ссылке из письма.

        Токен подтверждения свой, отличный от токена отписки, и гасится при
        первом использовании.
        """
        subscriber = await self._session.scalar(
            select(Subscriber).where(Subscriber.confirm_token == token),
        )
        if subscriber is None:
            raise NotFoundError("Ссылка недействительна")
        if not subscriber.is_confirmed:
            subscriber.is_confirmed = True
            subscriber.confirmed_at = datetime.now(UTC)
        subscriber.confirm_token = None
        await self._session.commit()
        return subscriber

    async def unsubscribe(self, token: str) -> None:
        """Отписка в один клик, как обещано в письме."""
        subscriber = await self._session.scalar(
            select(Subscriber).where(Subscriber.unsubscribe_token == token),
        )
        if subscriber is None:
            raise NotFoundError("Ссылка недействительна")
        subscriber.unsubscribed_at = datetime.now(UTC)
        await self._session.commit()

    async def active_count(self) -> int:
        """Число подтверждённых и не отписавшихся адресов."""
        return (
            await self._session.scalar(
                select(func.count())
                .select_from(Subscriber)
                .where(
                    Subscriber.is_confirmed.is_(True),
                    Subscriber.unsubscribed_at.is_(None),
                ),
            )
        ) or 0
