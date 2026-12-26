"""Контракт сообщений Leo: адрес API и пустой диалог гостя."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.models import Conversation
from app.shared.enums import Locale

API = "/api/v1/leo"


@pytest.fixture
async def conversation(session: AsyncSession) -> Conversation:
    """Пустой диалог гостя."""
    row = Conversation(anonymous_id="guest-contract", locale=Locale.RU)
    session.add(row)
    await session.commit()
    await session.refresh(row, ["messages"])
    return row
