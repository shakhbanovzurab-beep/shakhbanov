"""Узел `observe`: с чего начинается ход.

Снимает то, что известно до первого обращения к модели: действующий системный
промпт, последние реплики диалога и сам вопрос. Всё остальное состояние
обнуляется здесь же — узел открывает ход, и следы прошлого вопроса в нём
остаться не должны.
"""

from typing import Any

from langgraph.runtime import Runtime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.state import LeoState
from app.features.leo.models import Conversation, SystemPrompt
from app.features.leo.prompts import default_prompt
from app.shared.enums import Locale

MAX_HISTORY_MESSAGES = 20


async def system_prompt(session: AsyncSession, locale: Locale) -> str:
    """Активный промпт языковой версии из админки, иначе — значение по умолчанию.

    Промпт другой версии не подставляется никогда: английский диалог без
    своего промпта получает английский по умолчанию, а не русский из админки.
    Активных у версии может оказаться несколько — берётся свежий.
    """
    stored = await session.scalar(
        select(SystemPrompt)
        .where(SystemPrompt.is_active.is_(True), SystemPrompt.locale == locale)
        .order_by(SystemPrompt.version.desc())
        .limit(1),
    )
    return stored.content if stored is not None else default_prompt(locale)


def history(conversation: Conversation) -> list[dict[str, Any]]:
    """Последние реплики диалога в формате провайдера."""
    recent = conversation.messages[-MAX_HISTORY_MESSAGES:]
    return [
        {"role": m.role, "content": m.content}
        for m in recent
        if m.role in {"user", "assistant"} and m.content
    ]


async def observe(state: LeoState, runtime: Runtime[LeoContext]) -> dict[str, Any]:
    """Собирает исходный диалог для модели.

    Промпт читается из базы на каждый вопрос, а не кэшируется: правка в
    админке должна действовать со следующей реплики, а не со следующего
    перезапуска.
    """
    context = runtime.context
    prompt = await system_prompt(context.session, context.locale)
    return {
        "messages": [
            {"role": "system", "content": prompt},
            *history(context.conversation),
            {"role": "user", "content": state.question},
        ],
    }
