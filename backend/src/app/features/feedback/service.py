"""Приём вопроса из формы «Есть вопрос»."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import DomainError
from app.core.logging import get_logger
from app.core.mail import deliver
from app.core.telegram_events import Person, report_feedback
from app.features.feedback.emails import owner_letter, receipt_letter
from app.features.feedback.models import FeedbackMessage
from app.features.feedback.schemas import MAX_FEEDBACK_CHARS
from app.shared.context import RequestContext
from app.shared.usertext import normalize_user_text, visible_length

log = get_logger(__name__)


class FeedbackTooLongError(DomainError):
    """Вопрос длиннее допустимого — уже после нормализации."""

    code = "feedback_too_long"


class FeedbackService:
    """Сохраняет обращение и разносит его двумя письмами."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def submit(
        self,
        *,
        name: str,
        email: str,
        body: str,
        ctx: RequestContext,
    ) -> FeedbackMessage:
        """Принимает вопрос: строка в базу, письмо владельцу, расписка автору.

        Порядок именно такой. Обращение сначала попадает в базу и только потом
        уходит письмами: SMTP отвечает не всегда, и вопрос, существовавший
        лишь в недоставленном письме, исчезал бы бесследно вместе с отметкой
        согласия, которую закон велит хранить.
        """
        clean_name = normalize_user_text(name)
        clean_body = normalize_user_text(body)
        if visible_length(clean_body) > MAX_FEEDBACK_CHARS:
            raise FeedbackTooLongError(
                f"Вопрос длиннее {MAX_FEEDBACK_CHARS} символов",
            )
        if not clean_body:
            raise FeedbackTooLongError("Вопрос пуст", code="feedback_empty")

        now = datetime.now(UTC)
        message = FeedbackMessage(
            name=clean_name,
            email=email.strip().lower(),
            body=clean_body,
            locale=ctx.locale,
            consented_at=now,
            policy_revision=settings.privacy_policy_revision,
            ip_address=ctx.ip_address,
            user_agent=ctx.user_agent,
        )
        self._session.add(message)
        await self._session.commit()

        await self._notify(message)
        return message

    async def _notify(self, message: FeedbackMessage) -> None:
        """Письмо владельцу и расписка отправителю."""
        to_owner = settings.feedback_to_email or settings.smtp_from_email
        letter = owner_letter(
            name=message.name,
            email=message.email,
            body=message.body,
            locale=message.locale,
        )
        await deliver(
            to=to_owner,
            subject=letter.subject,
            text=letter.text,
            html=letter.html,
        )

        receipt = receipt_letter(message.locale, name=message.name, body=message.body)
        await deliver(
            to=message.email,
            subject=receipt.subject,
            text=receipt.text,
            html=receipt.html,
        )
        await report_feedback(
            person=Person(name=message.name, email=message.email, locale=message.locale.value),
        )
        log.info("feedback_received", feedback_id=str(message.id))
