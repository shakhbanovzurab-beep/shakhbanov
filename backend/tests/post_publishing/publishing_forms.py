"""Формы создания материала для проверок публикации."""

from app.features.posts.schemas import PostCreate, TranslationWrite
from app.shared.enums import Locale

BODY = "# Раздел\n\nТекст материала про разбор ряда.\n\n## Ещё\n\nПродолжение.\n"


def _translation(title: str, locale: Locale = Locale.RU) -> TranslationWrite:
    """Языковая версия для формы создания материала."""
    return TranslationWrite(locale=locale, title=title, lead=f"Лид «{title}».", body_md=BODY)


def _payload(title: str, locale: Locale = Locale.RU, **extra: object) -> PostCreate:
    """Форма создания одноязычного материала."""
    return PostCreate(translations=[_translation(title, locale)], **extra)  # type: ignore[arg-type]
