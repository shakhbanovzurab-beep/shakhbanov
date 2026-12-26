"""Письмо подтверждения подписки.

Вёрстка и палитра те же, что у писем аутентификации: карточка на тёплом фоне,
инлайновые стили, одна колонка. Собирается тем же макетом — иначе два письма
одного отправителя выглядели бы письмами из разных мест.
"""

from app.core.config import settings
from app.shared.enums import Locale
from app.shared.letters import Letter, compose_link_letter


def confirm_url(token: str) -> str:
    """Адрес подтверждения подписки."""
    return f"{settings.site_url}/newsletter/confirm/{token}"


def unsubscribe_url(token: str) -> str:
    """Адрес отписки в один клик.

    Стоит в каждом письме и в заголовке `List-Unsubscribe`: без него письмо
    считается спамом почтовыми фильтрами, а читателю остаётся кнопка «Это
    спам» вместо честной отписки.
    """
    return f"{settings.site_url}/newsletter/unsubscribe/{token}"


def subscribe_letter(locale: Locale, *, confirm_token: str, unsubscribe_token: str) -> Letter:
    """Письмо со ссылкой подтверждения адреса."""
    url = confirm_url(confirm_token)
    away = unsubscribe_url(unsubscribe_token)
    if locale is Locale.EN:
        return compose_link_letter(
            subject="Confirm your subscription",
            preheader="One click and the letters start arriving.",
            heading="Confirm your address",
            lead=(
                "Someone — we hope you — subscribed this address to the "
                "shakhbanov.org letter. Confirm it, and the next issue will "
                "arrive on schedule."
            ),
            button="Confirm subscription",
            fallback="If the button does not work, open this link:",
            footer=(
                f"You can unsubscribe at any time: {away}. "
                "If you did not subscribe, simply ignore this letter — "
                "without confirmation nothing will be sent."
            ),
            url=url,
        )
    return compose_link_letter(
        subject="Подтвердите подписку",
        preheader="Один клик — и письма начнут приходить.",
        heading="Подтвердите адрес",
        lead=(
            "Кто-то — надеемся, вы — подписал этот адрес на письмо "
            "shakhbanov.org. Подтвердите его, и следующий выпуск придёт "
            "по расписанию."
        ),
        button="Подтвердить подписку",
        fallback="Если кнопка не сработала, откройте ссылку:",
        footer=(
            f"Отписаться можно в любой момент: {away}. "
            "Если вы не подписывались, просто не отвечайте на это письмо — "
            "без подтверждения ничего отправлено не будет."
        ),
        url=url,
    )
