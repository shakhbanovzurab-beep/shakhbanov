"""Общие фикстуры: изолированная БД в памяти и клиент приложения."""

import asyncio
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.redis import RedisContainer

from app.core import alerts as alerts_module
from app.core import cache
from app.core import telegram as telegram_module
from app.core.cache import get_redis
from app.core.db import get_session
from app.core.events_bus import EventBus
from app.core.security import TOKEN_VERSION_CLAIM, TokenType, create_token
from app.features.auth import codes as auth_codes
from app.features.auth import oauth_service as auth_oauth
from app.features.auth import service as auth_service
from app.features.auth.service import registration as auth_registration
from app.features.auth.service import signin as auth_signin
from app.features.comments import notify as comment_notify
from app.features.feedback import service as feedback_service
from app.features.newsletter import service as newsletter_service
from app.features.payments import aftermath as payments_aftermath
from app.features.search import hybrid as hybrid_module
from app.features.users import email_change as user_email_change
from app.features.users.mailing import sender as digest_sender
from app.main import app
from app.models import (
    Base,
    Category,
    Post,
    PostStats,
    PostTranslation,
    Series,
    Tag,
    User,
)
from app.shared.content import parse_markdown
from app.shared.enums import Locale, PostStatus

# Автор, редактор, администратор, раздел и серия — данные, а не оснастка: они
# живут своим модулем и подключаются отсюда, чтобы оставаться видны всем тестам.
pytest_plugins = ["tests.default_records"]

POSTGRES_IMAGE = "postgres:17-alpine"
REDIS_IMAGE = "redis:7-alpine"

# Письма, отправленные в текущем тесте. Список общий и чистится перед каждым:
# помощникам в тестах нужен код подтверждения, а просить фикстуру аргументом в
# каждом тесте, который просто заводит аккаунт, — лишний шум.
OUTBOX: list[dict[str, str]] = []
# Сообщения владельцу в Telegram, отправленные в текущем тесте. Список общий и
# чистится перед каждым — по тем же причинам, что и OUTBOX.
TELEGRAM: list[str] = []


@pytest.fixture(autouse=True)
def offline_semantics() -> None:
    """Провайдеры эмбеддингов и переранжирования наружу не ходят.

    Без ключа OpenRouter их клиенты отказывают до первого запроса, и поиск
    честно уходит на полнотекстовую ветвь — ровно так, как в проде при
    просевшей семантике. Кэш при этом настоящий: см. `redis_client`.
    """
    assert hybrid_module is not None


@pytest.fixture(autouse=True)
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    """Перехватывает письма: тесты не ходят в SMTP."""
    OUTBOX.clear()

    async def _deliver(*, to: str, subject: str, text: str, html: str) -> None:
        OUTBOX.append({"to": to, "subject": subject, "text": text, "html": html})

    # Каждый модуль связывает `deliver` своим именем при импорте, поэтому
    # подменять приходится в каждом. Список общий: новый отправитель писем,
    # забытый здесь, ушёл бы из теста в настоящий SMTP.
    for module in (
        alerts_module,
        auth_codes,
        auth_oauth,
        auth_registration,
        auth_service,
        auth_signin,
        comment_notify,
        feedback_service,
        newsletter_service,
        payments_aftermath,
        user_email_change,
    ):
        monkeypatch.setattr(module, "deliver", _deliver)
    # Дайджест шлёт напрямую, а не через очередь: ему нужен исход отправки
    # для журнала доставок.
    monkeypatch.setattr(digest_sender, "send_now", _deliver)
    return OUTBOX


@pytest.fixture(autouse=True)
def telegram(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Перехватывает уведомления владельцу: тесты не ходят в Bot API.

    Подменяется `deliver` в самом модуле — через него проходят все сообщения,
    и ни один слайс не может отправить что-то мимо перехвата.
    """
    TELEGRAM.clear()

    async def _deliver(text: str) -> None:
        TELEGRAM.append(text)

    monkeypatch.setattr(telegram_module, "deliver", _deliver)
    return TELEGRAM


@pytest.fixture(scope="session")
def redis_url() -> Iterator[str]:
    """Поднимает Redis: счётчик обращений проверяется на настоящем хранилище.

    Скользящее окно — это Lua-скрипт поверх отсортированного множества. Ни один
    заменитель в памяти не воспроизводит его семантику, а проверять защиту от
    перебора на заглушке — значит не проверять её вовсе.
    """
    with RedisContainer(REDIS_IMAGE) as container:
        host = container.get_container_host_ip()
        port = container.get_exposed_port(container.port)
        yield f"redis://{host}:{port}/0"


@pytest.fixture(autouse=True)
async def redis_client(redis_url: str) -> AsyncIterator[Redis]:
    """Чистое хранилище на каждый тест: счётчики не протекают между ними.

    Подменяется и зависимость FastAPI, и общий клиент процесса: отметки
    фоновых задач и кэш модерации ходят к нему напрямую, а не через
    внедрение.
    """
    client: Redis = Redis.from_url(redis_url, decode_responses=True)
    await client.flushall()
    previous = cache.use(client)
    app.dependency_overrides[get_redis] = lambda: client
    try:
        yield client
    finally:
        app.dependency_overrides.pop(get_redis, None)
        cache.use(previous)
        await client.aclose()


async def _create_schema(dsn: str) -> None:
    """Разворачивает схему один раз на всю сессию тестов."""
    engine = create_async_engine(dsn, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()


@pytest.fixture(scope="session")
def postgres_dsn() -> Iterator[str]:
    """Поднимает PostgreSQL: тесты идут против той же СУБД, что и прод.

    Фикстура синхронная намеренно — asyncpg привязывает соединение к event loop,
    поэтому схему создаём в отдельном цикле и не делимся соединениями между тестами.
    """
    with PostgresContainer(POSTGRES_IMAGE, driver="asyncpg") as container:
        dsn = container.get_connection_url()
        asyncio.run(_create_schema(dsn))
        yield dsn


@pytest.fixture
async def session(postgres_dsn: str) -> AsyncIterator[AsyncSession]:
    """Сессия во внешней транзакции: после теста всё откатывается."""
    engine = create_async_engine(postgres_dsn, poolclass=NullPool)
    connection: AsyncConnection = await engine.connect()
    transaction = await connection.begin()
    factory = async_sessionmaker(bind=connection, expire_on_commit=False, autoflush=False)
    db = factory()
    try:
        yield db
    finally:
        await db.close()
        await transaction.rollback()
        await connection.close()
        await engine.dispose()


@pytest.fixture
async def client(
    session: AsyncSession,
    stub_bus: EventBus,
) -> AsyncIterator[AsyncClient]:
    """HTTP-клиент поверх приложения с подменённой сессией и заглушенной шиной."""
    del stub_bus  # фикстура нужна ради подмены методов EventBus

    async def _session_override() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = _session_override
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
    # Снимается только своя подмена: `redis_client` держит свою и убирает её
    # сам, а общая очистка стирала бы чужую и роняла порядок фикстур.
    app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def stub_bus(monkeypatch: pytest.MonkeyPatch) -> EventBus:
    """Шина-заглушка: тесты не поднимают NATS и ничего не публикуют наружу."""
    published: list[tuple[str, bytes]] = []

    async def _connect(self: EventBus) -> None:
        return None

    async def _close(self: EventBus) -> None:
        return None

    async def _publish(
        self: EventBus,
        subject: str,
        payload: bytes,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        del headers
        published.append((subject, payload))

    monkeypatch.setattr(EventBus, "connect", _connect)
    monkeypatch.setattr(EventBus, "close", _close)
    monkeypatch.setattr(EventBus, "publish", _publish)
    bus = EventBus()
    bus.published = published  # type: ignore[attr-defined]
    return bus


async def make_post(
    session: AsyncSession,
    author: User,
    *,
    slug: str,
    title_ru: str,
    title_en: str | None = None,
    category: Category | None = None,
    series: Series | None = None,
    series_position: int | None = None,
    tags: list[Tag] | None = None,
    status: PostStatus = PostStatus.PUBLISHED,
    published_at: datetime | None = None,
    views: int = 0,
    trending: float = 0.0,
    body_md: str = "# Заголовок\n\nТекст материала.\n\n## Раздел\n\nЕщё текст.",
) -> Post:
    """Фабрика материалов: собирает пост вместе с переводами и счётчиками."""
    parsed = parse_markdown(body_md, Locale.RU)
    post = Post(
        slug=slug,
        status=status,
        author_id=author.id,
        category_id=category.id if category else None,
        series_id=series.id if series else None,
        series_position=series_position,
        published_at=published_at
        or (datetime.now(UTC) if status == PostStatus.PUBLISHED else None),
        word_count=parsed.word_count,
        reading_time_minutes=parsed.reading_time_minutes,
        code_block_count=parsed.code_block_count,
        math_block_count=parsed.math_block_count,
        difficulty=parsed.difficulty,
    )
    post.translations.append(
        PostTranslation(
            locale=Locale.RU,
            slug=slug,
            title=title_ru,
            lead=f"Лид материала «{title_ru}».",
            body_md=body_md,
            body_html=parsed.html,
            toc=__import__("json").dumps(parsed.toc_json(), ensure_ascii=False),
        ),
    )
    if title_en:
        post.translations.append(
            PostTranslation(
                locale=Locale.EN,
                slug=f"{slug}-en",
                title=title_en,
                lead=f"Lead of «{title_en}».",
                body_md=body_md,
                body_html=parsed.html,
                toc=None,
            ),
        )
    # Присваиваем всегда: иначе пустая коллекция останется ленивой и
    # обращение к ней вне сессии вызовет MissingGreenlet.
    post.tags = list(tags or [])
    post.stats = PostStats(views=views, trending_score=trending)
    session.add(post)
    await session.commit()
    return post


def as_user(user: User) -> dict[str, str]:
    """Заголовок аутентификации от имени пользователя.

    Версия сессий входит в токен: без неё зависимость текущего пользователя
    отвергнет токен как отозванный.
    """
    token = create_token(
        user.id,
        TokenType.ACCESS,
        extra_claims={"role": user.role.value, TOKEN_VERSION_CLAIM: user.token_version},
    )
    return {"Authorization": f"Bearer {token}"}


def as_guest(anonymous_id: str) -> dict[str, str]:
    """Заголовок гостя: идентификатор берётся только из cookie."""
    return {"Cookie": f"shk_aid={anonymous_id}"}
