"""Ленты Google и Google DeepMind — обратно в опрос.

15 сентября обе ленты двенадцать раз подряд не ответили («All connection
attempts failed») и были отключены по правилу сломанной ленты. Отказ был
временным: 13 октября обе отвечают и отдают записи через `fetch.py`. Месяц
два главных первоисточника по нашей теме молчали, и этого никто не заметил —
отключение теперь сообщает человеку (`service.py`).

Адрес ленты Google сменился: прежний отвечает 301 на
`/innovation-and-ai/technology/ai/rss/`, и опрос идёт сразу туда, без
лишнего перехода.

Лента EleutherAI остаётся выключенной: на блоге больше нет ни RSS, ни Atom.

Revision ID: 0048_news_google_feeds_back
Revises: 0047_post_corrections
Create Date: 2026-10-13 09:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0048_news_google_feeds_back"
down_revision: str | Sequence[str] | None = "0047_post_corrections"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"
_OLD_GOOGLE = "https://blog.google/technology/ai/rss/"
_NEW_GOOGLE = "https://blog.google/innovation-and-ai/technology/ai/rss/"
_DEEPMIND = "https://deepmind.google/blog/rss.xml"


def upgrade() -> None:
    """Включает обе ленты и переводит Google на новый адрес."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.execute(
        sa.text(
            "UPDATE news_feeds SET url = :new WHERE url = :old",
        ).bindparams(new=_NEW_GOOGLE, old=_OLD_GOOGLE),
    )
    op.execute(
        sa.text(
            "UPDATE news_feeds SET enabled = true, failure_streak = 0, last_error = NULL "
            "WHERE url IN (:google, :deepmind)",
        ).bindparams(google=_NEW_GOOGLE, deepmind=_DEEPMIND),
    )


def downgrade() -> None:
    """Возвращает прежний адрес Google; ленты остаются включёнными."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.execute(
        sa.text(
            "UPDATE news_feeds SET url = :old WHERE url = :new",
        ).bindparams(new=_NEW_GOOGLE, old=_OLD_GOOGLE),
    )
