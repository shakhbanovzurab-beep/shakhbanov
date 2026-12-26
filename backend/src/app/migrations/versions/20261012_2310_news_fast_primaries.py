"""Первоисточники опрашиваются раз в пять минут.

Решение владельца 12 октября: получать новости первыми. Лаборатории переднего
края (OpenAI, Anthropic, Google, DeepMind, Mistral) уже стояли на пяти
минутах; теперь туда же идут остальные ленты первого уровня, стоявшие на
пятнадцати: AWS, GitHub, Google Research, Hugging Face, Meta, Microsoft
Research, NVIDIA, Qwen.

Ленты на часе не трогаются: регуляторы, Apple ML и EleutherAI пишут редко, и
частый опрос их ничего не ускорит. Издателю частота почти ничего не стоит:
опрос условный, и тело ленты приходит, только если что-то изменилось.

Revision ID: 0046_news_fast_primaries
Revises: 0045_news_radar
Create Date: 2026-10-12 23:10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0046_news_fast_primaries"
down_revision: str | Sequence[str] | None = "0045_news_radar"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"
_FAST = 300
_WAS = 900


def _retune(old: int, new: int) -> None:
    """Меняет интервал у лент первого уровня, стоящих на `old`."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.execute(
        sa.text(
            "UPDATE news_feeds AS f SET poll_interval_s = :new "
            "FROM news_sources AS s "
            "WHERE f.source_id = s.id AND s.tier = 1 AND f.poll_interval_s = :old",
        ).bindparams(old=old, new=new),
    )


def upgrade() -> None:
    """Пятнадцать минут — в пять."""
    _retune(_WAS, _FAST)


def downgrade() -> None:
    """Обратно на пятнадцать — кроме лабораторий, стоявших на пяти до этой ревизии."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.execute(
        sa.text(
            "UPDATE news_feeds AS f SET poll_interval_s = :was "
            "FROM news_sources AS s "
            "WHERE f.source_id = s.id AND s.tier = 1 AND f.poll_interval_s = :fast "
            "AND s.domain NOT IN ('anthropic.com', 'blog.google', 'deepmind.google', "
            "'mistral.ai', 'openai.com')",
        ).bindparams(was=_WAS, fast=_FAST),
    )
