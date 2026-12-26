"""Сервис Leo: диалоги, лимиты и сохранение реплик."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.errors import PermissionDeniedError, RateLimitedError
from app.features.leo import errors
from app.features.leo.agent import LeoAgent, persist_turn
from app.features.leo.llm import OpenRouterClient
from app.features.leo.models import AgentAction, Conversation, Feedback, Message
from app.features.leo.schemas import AskRequest, LeoUsageStats
from app.features.posts.repository import PostRepository
from app.shared.enums import Locale

GUEST_DAILY_QUESTION_LIMIT = 15
USER_DAILY_QUESTION_LIMIT = 120
STATS_WINDOW_DAYS = 7


@dataclass(frozen=True, slots=True)
class Viewer:
    """Кто обратился к агенту: аккаунт или гость с идентификатором браузера.

    Тип существует, чтобы «никто» нельзя было перепутать с «гостем». Раньше
    владение диалогом проверялось предикатом `anonymous_id == anonymous_id`, и
    у запроса без аккаунта и без cookie обе стороны равнялись NULL. SQLAlchemy
    превращала это в `anonymous_id IS NULL`, а диалоги вошедших пользователей
    хранятся именно с пустым `anonymous_id` — и список диалогов отдавал
    посторонние переписки, включая переписки администратора, любому запросу
    без единого заголовка.
    """

    user_id: UUID | None = None
    anonymous_id: str | None = None

    @property
    def is_known(self) -> bool:
        """Есть ли вообще кому принадлежать диалогу."""
        return self.user_id is not None or bool(self.anonymous_id)

    def owns(self, conversation: "Conversation") -> bool:
        """Принадлежит ли диалог обратившемуся."""
        if self.user_id is not None:
            return conversation.user_id == self.user_id
        if conversation.user_id is not None:
            # У диалога есть хозяин-аккаунт: гостю он не принадлежит никогда.
            return False
        return bool(self.anonymous_id) and conversation.anonymous_id == self.anonymous_id


class LeoService:
    """Владеет жизненным циклом диалога и следит за расходом."""

    def __init__(
        self,
        session: AsyncSession,
        llm: OpenRouterClient | None = None,
        sessions: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self._session = session
        self._llm = llm
        # Фабрика сессий для инструментов агента: с ней они идут одновременно.
        self._sessions = sessions

    async def _conversation(
        self,
        conversation_id: UUID,
        viewer: Viewer,
        locale: Locale,
    ) -> Conversation:
        """Достаёт диалог и проверяет, что он принадлежит обратившемуся.

        Язык проверяется наравне с владельцем. Переписка — такие же данные
        языковой версии, как и статьи: в истории русского диалога лежат русские
        заголовки, слаги и цитаты, и продолжать его английским вопросом значит
        подмешать их в английский ответ. Из интерфейса это не случается —
        смена языка перезагружает страницу и начинает диалог заново, — но
        `conversation_id` приходит из запроса, и полагаться на вежливость
        клиента изоляция не может.
        """
        if not viewer.is_known:
            raise errors.foreign_thread(locale)
        conversation = await self._session.scalar(
            select(Conversation)
            .where(Conversation.id == conversation_id)
            .options(selectinload(Conversation.messages)),
        )
        if conversation is None:
            raise errors.no_thread(locale)
        if not viewer.owns(conversation):
            raise errors.foreign_thread(locale)
        if conversation.locale != locale:
            raise errors.no_thread(locale)
        return conversation

    async def check_quota(self, viewer: Viewer, locale: Locale) -> None:
        """Дневной лимит вопросов: защита от исчерпания бюджета на токены.

        Вызывается из `start_or_resume`, то есть из точки, через которую
        проходят **все** входы в диалог. Раньше проверка стояла в `ask()`, а
        интерфейс ходит в `stream()` — и потоковый эндпоинт, самый дорогой в
        системе, не считал вопросы вовсе.
        """
        since = datetime.now(UTC) - timedelta(days=1)
        stmt = (
            select(func.count())
            .select_from(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(Message.role == "user", Message.created_at >= since)
        )
        if viewer.user_id is not None:
            stmt = stmt.where(Conversation.user_id == viewer.user_id)
            limit = USER_DAILY_QUESTION_LIMIT
        else:
            stmt = stmt.where(Conversation.anonymous_id == viewer.anonymous_id)
            limit = GUEST_DAILY_QUESTION_LIMIT

        asked = (await self._session.scalar(stmt)) or 0
        if asked >= limit:
            raise RateLimitedError.after(
                _seconds_until_tomorrow(),
                errors.QUOTA(locale, limit=limit),
                code="leo_quota_exceeded",
            )

    async def start_or_resume(
        self,
        payload: AskRequest,
        locale: Locale,
        viewer: Viewer,
    ) -> Conversation:
        """Находит существующий диалог или заводит новый.

        Лимит проверяется здесь: это единственная точка входа в диалог, и
        обойти её, выбрав другой маршрут, нельзя.
        """
        if not viewer.is_known:
            raise PermissionDeniedError(errors.VIEWER_UNKNOWN(locale), code="viewer_unknown")
        await self.check_quota(viewer, locale)

        if payload.conversation_id is not None:
            return await self._conversation(payload.conversation_id, viewer, locale)

        context_post_id = None
        if payload.context_post_slug:
            post = await PostRepository(self._session).get_by_slug(
                payload.context_post_slug,
                locale=locale,
            )
            context_post_id = post.id if post else None

        conversation = Conversation(
            user_id=viewer.user_id,
            anonymous_id=None if viewer.user_id else viewer.anonymous_id,
            locale=locale,
            context_post_id=context_post_id,
        )
        self._session.add(conversation)
        await self._session.commit()
        await self._session.refresh(conversation, ["messages"])
        return conversation

    async def ask(
        self,
        payload: AskRequest,
        locale: Locale,
        viewer: Viewer,
    ) -> tuple[Conversation, Message]:
        """Задаёт вопрос агенту и сохраняет обе реплики."""
        conversation = await self.start_or_resume(payload, locale, viewer)

        agent = LeoAgent(
            self._session,
            llm=self._llm,
            locale=locale,
            user_id=viewer.user_id,
            sessions=self._sessions,
        )
        outcome = await agent.answer(conversation, payload.question)

        user_message, assistant_message = persist_turn(conversation, payload.question, outcome)
        self._session.add_all([user_message, assistant_message])
        await self._session.commit()
        await self._session.refresh(assistant_message)
        return conversation, assistant_message

    async def list_conversations(
        self,
        viewer: Viewer,
        locale: Locale,
        limit: int = 20,
    ) -> list[Conversation]:
        """Диалоги обратившегося на его языке, свежие сверху.

        Запрос без опознанного обратившегося не выбирает ничего. Это не
        предикат, а короткое замыкание: предикат «владелец пуст» находит чужие
        строки, и именно так утекали чужие диалоги.

        Язык в условии по той же причине, по какой он стоит в чтении диалога:
        история русской переписки — это русские заголовки и слаги, и в списке
        английской версии ей делать нечего.
        """
        if not viewer.is_known:
            return []
        stmt = (
            select(Conversation)
            .where(Conversation.locale == locale)
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
        )
        stmt = (
            stmt.where(Conversation.user_id == viewer.user_id)
            if viewer.user_id is not None
            else stmt.where(
                Conversation.user_id.is_(None),
                Conversation.anonymous_id == viewer.anonymous_id,
            )
        )
        return list((await self._session.scalars(stmt)).all())

    async def get_conversation(
        self,
        conversation_id: UUID,
        viewer: Viewer,
        locale: Locale,
    ) -> Conversation:
        """Диалог целиком со всеми репликами — если он этой языковой версии."""
        return await self._conversation(conversation_id, viewer, locale)

    async def leave_feedback(
        self,
        message_id: UUID,
        viewer: Viewer,
        rating: int,
        reason: str | None,
        locale: Locale,
    ) -> Feedback:
        """Записывает оценку ответа; отрицательная помечает диалог для разбора.

        Оценить можно только реплику из своего диалога. Без этой проверки
        отрицательная оценка по чужому идентификатору помечала чужой диалог
        для разбора — то есть отправляла чужую переписку на просмотр редакции.
        """
        message = await self._session.get(Message, message_id)
        conversation = (
            await self._session.get(Conversation, message.conversation_id) if message else None
        )
        if conversation is None or not viewer.owns(conversation):
            raise errors.no_answer(locale)

        feedback = Feedback(
            message_id=message_id,
            user_id=viewer.user_id,
            rating=rating,
            reason=reason,
        )
        self._session.add(feedback)
        if rating < 0:
            conversation.is_flagged = True
        await self._session.commit()
        return feedback

    async def recent_actions(
        self,
        conversation_id: UUID | None = None,
        limit: int = 50,
    ) -> list[AgentAction]:
        """Что агент делал в интерфейсе: свежее сверху.

        Для админки: по этим строкам видно, что именно он поменял в блоке, что
        было до и что стало. Без них «агент испортил мой ноутбук» — слово
        читателя против слова разработчика.
        """
        stmt = select(AgentAction).order_by(AgentAction.created_at.desc()).limit(limit)
        if conversation_id is not None:
            stmt = stmt.where(AgentAction.conversation_id == conversation_id)
        return list((await self._session.scalars(stmt)).all())

    async def usage_stats(self) -> LeoUsageStats:
        """Сводка для админки за последнюю неделю."""
        since = datetime.now(UTC) - timedelta(days=STATS_WINDOW_DAYS)
        conversations = (
            await self._session.scalar(
                select(func.count())
                .select_from(Conversation)
                .where(Conversation.created_at >= since),
            )
        ) or 0
        turns = (
            await self._session.scalar(
                select(func.count()).select_from(Message).where(Message.created_at >= since),
            )
        ) or 0
        cost = (
            await self._session.scalar(
                select(func.coalesce(func.sum(Message.cost_usd), 0.0)).where(
                    Message.created_at >= since
                ),
            )
        ) or 0.0
        complaints = (
            await self._session.scalar(
                select(func.count())
                .select_from(Feedback)
                .where(Feedback.rating < 0, Feedback.is_resolved.is_(False)),
            )
        ) or 0

        return LeoUsageStats(
            conversations_7d=conversations,
            average_turns=round(turns / conversations, 2) if conversations else 0.0,
            cost_usd_7d=round(float(cost), 2),
            complaints_open=complaints,
        )

    @staticmethod
    def daily_budget_exceeded(spent_tokens: int) -> bool:
        """Проверка общего дневного бюджета на токены."""
        return spent_tokens >= settings.leo_daily_token_budget


def _seconds_until_tomorrow() -> int:
    """Сколько секунд до полуночи UTC — когда лимит вопросов обнулится."""
    now = datetime.now(UTC)
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((tomorrow - now).total_seconds()))
