"""Отказы Leo на языке читателя.

Ошибку Leo читатель видит текстом: репликой в потоке или сообщением рядом с
полем вопроса. Значит, и она — слова этой версии сайта. Отказы самого Leo
(чужой диалог, исчерпанный лимит, страница другой версии) собираются здесь
сразу на языке обращения. Отказы соседей — клиента модели, общей
инфраструктуры — приходят со своим текстом, написанным для журнала; читателю
вместо него уходит фраза по коду ошибки, а текст, который на его языке не
написан, не уходит вовсе.
"""

import copy
from typing import Final

from app.core.errors import ConflictError, DomainError, NotFoundError, PermissionDeniedError
from app.features.leo.i18n import Phrase
from app.features.leo.language import shown
from app.shared.enums import Locale

UNAVAILABLE = Phrase(
    "Leo сейчас недоступен, попробуйте позже.",
    "Leo is unavailable right now, please try again later.",
)
SOMETHING_WRONG = Phrase(
    "Что-то пошло не так. Попробуйте ещё раз.",
    "Something went wrong. Please try again.",
)

# Коды, за которыми для читателя стоит одна и та же фраза. Подробность —
# не настроен ключ, провайдер ответил пустотой — нужна журналу, а не ему.
BY_CODE: Final[dict[str, Phrase]] = {
    "llm_unavailable": UNAVAILABLE,
    "llm_busy": UNAVAILABLE,
    "llm_not_configured": UNAVAILABLE,
}

FOREIGN_THREAD = Phrase("Это чужой диалог.", "This conversation is not yours.")
NO_THREAD = Phrase("Диалог не найден.", "Conversation not found.")
NO_ANSWER = Phrase("Ответ не найден.", "Answer not found.")
VIEWER_UNKNOWN = Phrase(
    "Не удалось определить сессию. Обновите страницу.",
    "Could not identify the session. Please reload the page.",
)
QUOTA = Phrase(
    "Дневной лимит вопросов исчерпан ({limit}). Попробуйте завтра.",
    "The daily question limit is used up ({limit}). Please try again tomorrow.",
)
STALE_RESUME = Phrase(
    "Этот ход уже не ждёт действия — продолжать нечего.",
    "This turn is no longer waiting for an action — there is nothing to continue.",
)
OTHER_VERSION = Phrase(
    "Вопрос пришёл со страницы другой языковой версии сайта. Обновите страницу.",
    "The question came from a page of the other language version. Please reload the page.",
)


def reader_message(exc: DomainError, locale: Locale) -> str:
    """Текст отказа, который можно показать читателю этой версии."""
    phrase = BY_CODE.get(exc.code)
    if phrase is not None:
        return phrase(locale)
    return exc.message if shown(exc.message, locale) else SOMETHING_WRONG(locale)


def for_reader(exc: DomainError, locale: Locale) -> DomainError:
    """Тот же отказ — тот же статус, код и заголовки, — но словами читателя."""
    message = reader_message(exc, locale)
    clone = copy.copy(exc)
    clone.message = message
    clone.args = (message,)
    return clone


def foreign_thread(locale: Locale) -> PermissionDeniedError:
    """Диалог принадлежит другому."""
    return PermissionDeniedError(FOREIGN_THREAD(locale))


def no_thread(locale: Locale) -> NotFoundError:
    """Диалога нет — или он другой языковой версии, что для читателя одно и то же."""
    return NotFoundError(NO_THREAD(locale))


def no_answer(locale: Locale) -> NotFoundError:
    """Реплики нет — или она не из диалога читателя."""
    return NotFoundError(NO_ANSWER(locale))


def other_version(locale: Locale) -> ConflictError:
    """Страница вопроса принадлежит другой языковой версии сайта."""
    return ConflictError(OTHER_VERSION(locale), code="leo_locale_mismatch")
