"""Учебные задания: условие для читателя и правила проверки для сервера.

Две половины в одной таблице и это намеренно. Условие, заготовка и подсказки
уходят в браузер; эталонное решение, порядок строк и требования к коду — нет
и никогда. Разделять их по таблицам незачем: разделять надо по схеме ответа,
и это делает `ExerciseRead`, где второй половины просто не существует.

До этой модели задания жили в моке фронтенда — вместе с эталонами. Мок
попадал в сборку, и любой читатель мог открыть исходники вкладки и прочитать
решение каждого задания. Проверка при этом не работала вовсе: сервер отвечал
«проверка ещё не настроена» на любое решение.
"""

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Exercise(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Задание учебной среды."""

    __tablename__ = "lab_exercises"

    # Имя, которым задание адресуют фронтенд и агент: `sql-actors-1977-brazil`.
    # Внешний ключ у него человеческий, а не UUID, потому что оно стоит в
    # тексте статьи в директиве `::: widget`.
    slug: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    language: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(300))
    statement: Mapped[str] = mapped_column(Text)
    # Уточняющие требования: показываются читателю списком под условием.
    requirements: Mapped[list[str]] = mapped_column(JSONB, default=list)
    starter_code: Mapped[str] = mapped_column(Text, default="")
    dataset_id: Mapped[str | None] = mapped_column(String(64), default=None)
    # Подсказки открываются по одной, по нажатию читателя.
    hints: Mapped[list[str]] = mapped_column(JSONB, default=list)
    timeout_ms: Mapped[int | None] = mapped_column(Integer, default=None)
    course: Mapped[str | None] = mapped_column(String(128), default=None, index=True)
    article_slug: Mapped[str | None] = mapped_column(String(200), default=None, index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    # --- Половина, которая наружу не уходит ------------------------------

    # Эталонное решение. По нему сверяется результат читателя — и только на
    # сервере: отдать его наружу значит отдать ответ на задание.
    solution: Mapped[str] = mapped_column(Text, default="")
    # Важен ли порядок строк. У «первых пяти по убыванию» — важен, у
    # «выведите список» — нет, и придираться к нему было бы нечестно.
    order_matters: Mapped[bool] = mapped_column(Boolean, default=False)
    # Требования к самому коду в декларативном виде: `mentions` ищет слово
    # мимо строковых литералов, `contains` — где угодно. Кода здесь нет и быть
    # не может: правило из базы не должно уметь исполняться.
    rules: Mapped[list[dict[str, object]]] = mapped_column(JSONB, default=list)
    # Куда смотреть, если результат не сошёлся. Направление, а не решение.
    hint: Mapped[str] = mapped_column(Text, default="")


__all__ = ["Exercise"]
