"""Языковая изоляция: переписка — такие же данные языковой версии, как и статьи."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.models import Conversation
from app.shared.enums import Locale
from tests.conftest import as_guest


async def test_thread_of_another_version_is_not_found(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Русский диалог для английской версии не существует.

    В истории русской переписки лежат русские заголовки, слаги и цитаты.
    Продолжить её английским вопросом — это подмешать их в английский ответ,
    и никакой отсев на выдаче инструментов этого уже не поймает.
    """
    russian = Conversation(anonymous_id="guest-1", locale=Locale.RU, title="Русский диалог")
    session.add(russian)
    await session.commit()

    own = await client.get(f"/api/v1/leo/threads/{russian.id}", headers=as_guest("guest-1"))
    across = await client.get(
        f"/api/v1/leo/threads/{russian.id}?locale=en",
        headers=as_guest("guest-1"),
    )

    assert own.status_code == 200
    assert across.status_code == 404


async def test_history_is_listed_per_version(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """В списке диалогов английской версии русских переписок нет."""
    session.add_all(
        [
            Conversation(anonymous_id="guest-1", locale=Locale.RU, title="Русский диалог"),
            Conversation(anonymous_id="guest-1", locale=Locale.EN, title="English thread"),
        ],
    )
    await session.commit()

    russian = await client.get("/api/v1/leo/threads", headers=as_guest("guest-1"))
    english = await client.get("/api/v1/leo/threads?locale=en", headers=as_guest("guest-1"))

    assert [row["title"] for row in russian.json()] == ["Русский диалог"]
    assert [row["title"] for row in english.json()] == ["English thread"]
