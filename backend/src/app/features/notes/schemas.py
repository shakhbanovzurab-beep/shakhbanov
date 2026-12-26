"""Схемы заметок."""

from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.shared.usertext import normalize_user_text, visible_length

# Сколько знаков помещается в заметку. Верхний предел схемы вчетверо больше
# настоящего: до нормализации ту же строку можно набрать невидимыми
# символами, и отвергать её нужно за длину, а не за размер тела запроса.
MAX_NOTE_CHARS = 2000
MAX_COMMENT_CHARS = 1000


def _clean(raw: str) -> str:
    """Нормализует присланный текст: невидимое вырезается, пробелы схлопываются."""
    return normalize_user_text(raw)


class NoteCreate(BaseModel):
    """Сохранение выделенного фрагмента.

    Материал называется идентификатором или слагом — смотря кто сохраняет.
    Выделение в статье знает и то и другое, а панель Leo видит только адрес
    страницы: заставлять её ходить за идентификатором отдельным запросом ради
    одной заметки незачем.
    """

    model_config = ConfigDict(extra="forbid")

    post_id: UUID | None = None
    post_slug: Annotated[str | None, Field(min_length=1, max_length=200)] = None
    text: Annotated[str, Field(min_length=1, max_length=MAX_NOTE_CHARS * 4)]
    anchor_start: Annotated[int | None, Field(ge=0)] = None
    anchor_end: Annotated[int | None, Field(ge=0)] = None
    comment: Annotated[str | None, Field(max_length=MAX_COMMENT_CHARS * 4)] = None

    @field_validator("text")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        """Текст заметки: нормализация и честная длина.

        Прежде текст обрезался молча на две тысячи знаков — читатель сохранял
        выделение и обнаруживал в кабинете его половину. Длинное выделение
        честнее отвергнуть, чем принять наполовину.
        """
        text = _clean(value)
        if not text:
            message = "Заметка пустая"
            raise ValueError(message)
        if visible_length(text) > MAX_NOTE_CHARS:
            message = f"Фрагмент длиннее {MAX_NOTE_CHARS} символов — выделите меньше"
            raise ValueError(message)
        return text

    @field_validator("comment")
    @classmethod
    def _clean_comment(cls, value: str | None) -> str | None:
        """Своя приписка к заметке."""
        if value is None:
            return None
        comment = _clean(value)
        if not comment:
            return None
        if visible_length(comment) > MAX_COMMENT_CHARS:
            message = f"Заметка длиннее {MAX_COMMENT_CHARS} символов"
            raise ValueError(message)
        return comment

    @model_validator(mode="after")
    def _names_the_post(self) -> Self:
        """Материал должен быть назван — и назван один раз."""
        if (self.post_id is None) == (self.post_slug is None):
            message = "Назови материал: либо post_id, либо post_slug"
            raise ValueError(message)
        if (
            self.anchor_start is not None
            and self.anchor_end is not None
            and self.anchor_end <= self.anchor_start
        ):
            message = "Конец выделения раньше его начала"
            raise ValueError(message)
        return self


class NoteUpdate(BaseModel):
    """Правка своей приписки к заметке.

    Выделенный текст не правится: это цитата из чужого материала, и
    возможность её переписать превратила бы заметку в способ приписать автору
    то, чего он не писал. Правится только собственный комментарий читателя.
    """

    model_config = ConfigDict(extra="forbid")

    comment: Annotated[str | None, Field(max_length=MAX_COMMENT_CHARS * 4)] = None

    @field_validator("comment")
    @classmethod
    def _clean_comment(cls, value: str | None) -> str | None:
        """Пустая приписка означает «убрать приписку»."""
        if value is None:
            return None
        comment = _clean(value)
        if not comment:
            return None
        if visible_length(comment) > MAX_COMMENT_CHARS:
            message = f"Заметка длиннее {MAX_COMMENT_CHARS} символов"
            raise ValueError(message)
        return comment


class NoteIds(BaseModel):
    """Список заметок для действия над многими сразу."""

    model_config = ConfigDict(extra="forbid")

    ids: Annotated[list[UUID], Field(min_length=1, max_length=200)]


class NoteRead(BaseModel):
    """Заметка вместе с материалом-источником."""

    id: UUID
    text: str
    comment: str | None = None
    post_id: UUID
    post_slug: str | None = None
    post_title: str | None = None
    # Материал мог уйти в черновики или в архив уже после того, как из него
    # сохранили фрагмент. Ссылка в этом случае ведёт на 404, и честнее сказать
    # об этом здесь, чем показать читателю пустую страницу.
    post_available: bool = True
    # Куда вести по нажатию: материал и якорь на позицию выделения.
    url: str | None = None
    anchor_start: int | None = None
    anchor_end: int | None = None
    created_at: datetime
    updated_at: datetime


class NoteCreated(BaseModel):
    """Ответ на сохранение фрагмента.

    `duplicate` отвечает на вопрос, который иначе задаёт интерфейс: повторное
    сохранение того же фрагмента ничего не создаёт, и говорить об этом
    «сохранено» было бы неправдой.
    """

    id: UUID
    duplicate: bool = False
