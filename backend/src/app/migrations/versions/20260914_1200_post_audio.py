"""Озвучка материалов.

Две таблицы: дорожка на языковую версию и метки времени по предложениям.

Привязка к переводу, а не к материалу — потому что русский и английский тексты
это разные тексты, читает их разный голос и длительность у них своя. Строка
одна на перевод: действующая озвучка у версии одна, прошлые попытки не
хранятся.

Байтовые границы кусков лежат в базе не для отладки. Файл собран склейкой
кадров MP3 постоянного битрейта, по куску на предложение, и по этим границам
пересборка вырезает из прошлого файла всё, что автор не переписывал. Без них
правка одной запятой означала бы повторный синтез всей статьи.

Прогресс чтения получает номер предложения. Доля прокрутки и якорь раздела
отвечают на вопрос «сколько осталось» и «в каком разделе», но перевести их в
секунды звука нечем: между чтением и слушанием нужна общая единица, и это
предложение. По нему «Слушать» начинает с того места, где читатель
остановился, а возврат к тексту прокручивает страницу туда, где голос.

Revision ID: 0029_post_audio
Revises: 0028_reading_anchor
Create Date: 2026-09-14 12:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0029_post_audio"
down_revision: str | Sequence[str] | None = "0028_reading_anchor"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCK_TIMEOUT = "5s"

_STATUSES = ("pending", "running", "ready", "stale", "failed")


def upgrade() -> None:
    """Заводит дорожки, метки предложений и точку слушания в прогрессе."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))

    op.create_table(
        "post_audio",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("translation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum(*_STATUSES, native_enum=False, length=32, name="audiostatus"),
            nullable=False,
        ),
        sa.Column("voice", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("audio_key", sa.String(length=512), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("segment_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("text_hash", sa.String(length=64), nullable=False),
        sa.Column("audit_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("audit_report", postgresql.JSONB(), nullable=True),
        sa.Column("failure", sa.Text(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["translation_id"],
            ["post_translations.id"],
            name="fk_post_audio_translation_id_post_translations",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("translation_id", name="post_audio_translation"),
    )
    op.create_index("ix_post_audio_created_at", "post_audio", ["created_at"])
    op.create_index("ix_post_audio_status", "post_audio", ["status"])
    op.create_index("ix_post_audio_text_hash", "post_audio", ["text_hash"])
    op.create_index("ix_post_audio_translation_id", "post_audio", ["translation_id"])

    op.create_table(
        "post_audio_segments",
        sa.Column("audio_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("ordinal", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("byte_start", sa.Integer(), nullable=False),
        sa.Column("byte_length", sa.Integer(), nullable=False),
        sa.Column("text_hash", sa.String(length=64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["audio_id"],
            ["post_audio.id"],
            name="fk_post_audio_segments_audio_id_post_audio",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_post_audio_segments_created_at", "post_audio_segments", ["created_at"])
    op.create_index("ix_post_audio_segments_hash", "post_audio_segments", ["audio_id", "text_hash"])

    op.add_column("reading_progress", sa.Column("segment", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Убирает озвучку и точку слушания."""
    op.execute(sa.text(f"SET lock_timeout = '{_LOCK_TIMEOUT}'"))
    op.drop_column("reading_progress", "segment")
    op.drop_table("post_audio_segments")
    op.drop_table("post_audio")
