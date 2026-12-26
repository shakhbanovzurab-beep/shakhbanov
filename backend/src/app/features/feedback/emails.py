"""Письма формы «Есть вопрос»: владельцу — вопрос, читателю — расписка.

Оба письма собираются тем же макетом, что письма входа и подписки: карточка
на тёплом фоне, одна колонка, инлайновые стили. Общий макет здесь не роскошь,
а условие узнаваемости — читатель получает расписку от того же отправителя,
от которого придёт ответ.
"""

from app.shared.enums import Locale
from app.shared.letters import Letter, compose_note_letter


def owner_letter(*, name: str, email: str, body: str, locale: Locale) -> Letter:
    """Письмо владельцу: кто спросил, с какого адреса и о чём.

    Тема несёт имя отправителя: в списке писем видно, кто написал, до того
    как письмо открыто. Сам вопрос идёт цитатой и экранируется — его писал
    посторонний человек.
    """
    language = "английском" if locale is Locale.EN else "русском"
    return compose_note_letter(
        subject=f"Вопрос с сайта: {name}",
        preheader=f"{name} <{email}> задал вопрос через форму «Есть вопрос».",
        heading="Новый вопрос",
        lead=f"{name} <{email}> написал на {language} языке.",
        footer=f"Ответить можно прямо на этот адрес: {email}.",
        quote=body,
    )


def receipt_letter(locale: Locale, *, name: str, body: str) -> Letter:
    """Расписка читателю: вопрос дошёл, вот что именно было отправлено.

    Копия вопроса возвращается отправителю намеренно: форма не сохраняет
    черновик, и человек, отправивший длинный текст, иначе остаётся без него.
    """
    if locale is Locale.EN:
        return compose_note_letter(
            subject="Your question has arrived",
            preheader="The question is with me; the answer will come to this address.",
            heading=f"Thank you, {name}",
            lead=(
                "Your question has arrived and I will answer it myself — "
                "usually within a couple of days. Here is what was sent:"
            ),
            footer=(
                "This email was sent because this address was entered in the "
                "question form on shakhbanov.org. If it was not you, simply "
                "delete the letter: nothing else will follow."
            ),
            quote=body,
        )
    return compose_note_letter(
        subject="Вопрос получен",
        preheader="Вопрос дошёл; ответ придёт на этот адрес.",
        heading=f"Спасибо, {name}",
        lead=(
            "Вопрос дошёл, и отвечать на него буду я сам — обычно в течение "
            "пары дней. Вот что было отправлено:"
        ),
        footer=(
            "Письмо пришло потому, что этот адрес указали в форме вопроса на "
            "shakhbanov.org. Если это были не вы — просто удалите письмо: "
            "больше ничего не придёт."
        ),
        quote=body,
    )
