"""Озвучка материала: сам файл и временные метки предложений."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.features.posts.models import PostTranslation
from app.shared.enums import AudioStatus


class PostAudio(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Звуковая дорожка языковой версии материала.

    Привязка к переводу, а не к материалу: русский и английский тексты — разные
    тексты, читает их разный голос, и длительность у них своя. Строка одна на
    перевод, потому что действующая озвучка у версии одна; прошлые попытки не
    хранятся, файл переписывается новым.
    """

    __tablename__ = "post_audio"
    __table_args__ = (UniqueConstraint("translation_id", name="post_audio_translation"),)

    translation_id: Mapped[UUID] = mapped_column(
        ForeignKey("post_translations.id", ondelete="CASCADE"),
        index=True,
    )
    status: Mapped[AudioStatus] = mapped_column(default=AudioStatus.PENDING, index=True)

    # Чем озвучено. Хранится вместе с дорожкой, а не только в настройках:
    # смена голоса в конфиге не должна молча выдавать прежние файлы за новый
    # голос, а список «что чем озвучено» — первый вопрос при разборе жалобы на
    # качество.
    voice: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(128))

    # Ключ дорожки в объектном хранилище. Публичный адрес собирается из настроек
    # и в базе не лежит: смена CDN-домена иначе потребовала бы переписать
    # каждую строку. Ленты меток здесь нет: она не файл, а ответ API — её
    # читает `fetch`, и кросс-доменный запрос к хранилищу молча упирался бы
    # в CORS.
    audio_key: Mapped[str | None] = mapped_column(String(512), default=None)

    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    segment_count: Mapped[int] = mapped_column(Integer, default=0)

    # Отпечаток озвученного текста: по нему публикация узнаёт, что материал
    # правили и звук больше не соответствует словам. Считается по тем же
    # кускам, что уходили в синтез, поэтому правка пробела его не двигает, а
    # правка фразы двигает.
    text_hash: Mapped[str] = mapped_column(String(64), index=True)

    # Итог аудита. Оценка — доля кусков, прошедших проверку; отчёт хранит
    # разбор по каждому спорному куску, чтобы «озвучка не принята» можно было
    # прочитать, а не перезапускать вслепую.
    audit_score: Mapped[float] = mapped_column(Float, default=0.0)
    audit_report: Mapped[dict[str, object] | None] = mapped_column(JSONB, default=None)

    # Почему последняя сборка не удалась. Пусто у успешной.
    failure: Mapped[str | None] = mapped_column(Text, default=None)
    generated_at: Mapped[datetime | None] = mapped_column(default=None)

    translation: Mapped[PostTranslation] = relationship()
    segments: Mapped[list["AudioSegment"]] = relationship(
        back_populates="audio",
        cascade="all, delete-orphan",
        order_by="AudioSegment.ordinal",
    )

    @property
    def is_playable(self) -> bool:
        """Дорожку можно отдавать читателю."""
        return self.status == AudioStatus.READY and self.audio_key is not None


class AudioSegment(TimestampMixin, Base):
    """Предложение внутри дорожки: когда звучит и какими байтами записано.

    Байтовые границы хранятся не для отладки. Файл собран склейкой кадров MP3
    постоянного битрейта — по куску на предложение, — и это делает пересборку
    после правки дешёвой: неизменившиеся куски вырезаются из прошлого файла по
    этим границам, а синтезируется только то, что автор действительно
    переписал. Без них правка одной запятой стоила бы повторной озвучки всей
    статьи — на длинном руководстве это десятки минут и полный счёт от
    провайдера.
    """

    __tablename__ = "post_audio_segments"
    # Отдельного ограничения уникальности на пару «дорожка, номер» здесь нет:
    # она и есть первичный ключ, и второе такое же ограничение означало бы
    # второй индекс по тем же столбцам — место и замедление записи ни за что.
    __table_args__ = (
        # Поиск куска по отпечатку текста при пересборке: без индекса это
        # последовательный проход по всем предложениям всех материалов.
        Index("ix_post_audio_segments_hash", "audio_id", "text_hash"),
    )

    audio_id: Mapped[UUID] = mapped_column(
        ForeignKey("post_audio.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # Номер предложения в тексте — тот же, что в пометке `data-s` разметки.
    ordinal: Mapped[int] = mapped_column(Integer, primary_key=True)

    start_ms: Mapped[int] = mapped_column(Integer)
    end_ms: Mapped[int] = mapped_column(Integer)
    byte_start: Mapped[int] = mapped_column(Integer)
    byte_length: Mapped[int] = mapped_column(Integer)

    #: Отпечаток текста вместе с голосом и моделью: ключ повторного
    #: использования звука между сборками.
    text_hash: Mapped[str] = mapped_column(String(64))
    #: Озвученный текст. Нужен аудиту, который сверяет расшифровку со словами.
    text: Mapped[str] = mapped_column(Text)

    audio: Mapped[PostAudio] = relationship(back_populates="segments")
