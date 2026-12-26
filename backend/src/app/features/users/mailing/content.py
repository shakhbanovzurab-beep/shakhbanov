"""О чём письмо: подборка материалов и ссылка отписки."""

from datetime import datetime
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.security import TokenType, create_token
from app.features.posts.models import Post, PostTranslation
from app.features.recsys.service import RecommendationService
from app.features.users.emails import DigestEntry
from app.features.users.models import User
from app.shared.enums import Locale, PostStatus
from app.shared.paths import article_path

# Сколько материалов помещается в письмо. Дайджест — это повод вернуться, а не
# полная выгрузка каталога: длинный список читают до третьего пункта.
MAX_ENTRIES: Final = 5
# Из скольких материалов недели выбираются эти пять. Потолок нужен на случай
# недели с двадцатью публикациями: переставлять их все ради пяти строк письма
# незачем.
CANDIDATE_LIMIT: Final = 20


def unsubscribe_url(user_id: UUID) -> str:
    """Ссылка «отписаться» для подвала письма и заголовка List-Unsubscribe.

    Токен подписан и живёт год: письмо находят в ящике спустя месяцы, а
    ссылка, отвечающая «срок истёк», — это причина нажать «спам» вместо неё.
    """
    token = create_token(user_id, TokenType.UNSUBSCRIBE)
    return f"{settings.site_url}/account/unsubscribe#token={token}"


async def collect_entries(
    session: AsyncSession,
    user: User,
    since: datetime,
) -> list[DigestEntry]:
    """Материалы, вышедшие с прошлого письма, в порядке интересов читателя.

    Порядок — не косметика. За неделю выходит несколько материалов, читают из
    письма один-два, и какие именно — решает первая позиция. «Сначала свежее»
    отвечает на вопрос «что нового», а не «что нового **мне**»; второй ответ у
    системы уже есть, и не воспользоваться им означало бы держать
    рекомендатель ради одной страницы.

    Персонализация подчиняется тому же тумблеру, что и лента: выключенная, она
    возвращает порядок по дате. Решение принимает рекомендатель — здесь о
    настройке не знают, чтобы правило не разъехалось с лентой.
    """
    rows = (
        (
            await session.execute(
                select(Post)
                .join(PostTranslation, PostTranslation.post_id == Post.id)
                .where(
                    Post.status == PostStatus.PUBLISHED,
                    Post.published_at.is_not(None),
                    Post.published_at >= since,
                    PostTranslation.locale == user.locale,
                )
                .options(selectinload(Post.category), selectinload(Post.translations))
                .order_by(Post.published_at.desc())
                .limit(CANDIDATE_LIMIT),
            )
        )
        .unique()
        .scalars()
        .all()
    )
    if not rows:
        return []

    ranked = await RecommendationService(session).rank_by_affinity(rows, user.id)
    minutes = "мин чтения" if user.locale == Locale.RU else "min read"
    entries: list[DigestEntry] = []
    for post in ranked[:MAX_ENTRIES]:
        translation = next(
            (item for item in post.translations if item.locale == user.locale),
            None,
        )
        if translation is None:
            continue
        entries.append(
            DigestEntry(
                title=translation.title,
                lead=translation.lead,
                url=f"{settings.site_url}{article_path(translation.locale, translation.slug)}",
                meta=f"{post.reading_time_minutes} {minutes}",
            ),
        )
    return entries
