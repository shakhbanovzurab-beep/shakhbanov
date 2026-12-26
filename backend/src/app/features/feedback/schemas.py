"""Схемы формы «Есть вопрос»."""

from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field

from app.core.config import settings

# Видимая длина вопроса берётся из настроек, а поле принимает с запасом:
# нормализация выбрасывает невидимые символы и лишние комбинирующие метки,
# поэтому сырая строка законно бывает длиннее итоговой. Потолок сырого ввода
# всё равно нужен — иначе на нормализацию мегабайта чужого текста уйдёт
# процессорное время ещё до всякой проверки.
MAX_FEEDBACK_CHARS = settings.feedback_max_chars
MAX_RAW_FEEDBACK_CHARS = MAX_FEEDBACK_CHARS * 4


class FeedbackCreate(BaseModel):
    """Вопрос читателя.

    Согласие — `Literal[True]`, а не `bool`: галочка, которую можно прислать
    снятой, согласием не является, и проверять её в сервисе означало бы
    принять запрос, а потом отказать. Здесь отказ приходит валидацией, до
    единой строки работы.
    """

    name: Annotated[str, Field(min_length=2, max_length=120)]
    email: EmailStr
    body: Annotated[str, Field(min_length=1, max_length=MAX_RAW_FEEDBACK_CHARS)]
    accepted_privacy: Literal[True]
    captcha_token: Annotated[str | None, Field(max_length=4096)] = None


class FeedbackAccepted(BaseModel):
    """Ответ на принятое обращение."""

    status: Literal["accepted"] = "accepted"
