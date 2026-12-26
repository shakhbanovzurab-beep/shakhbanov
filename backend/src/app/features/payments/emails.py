"""Письмо покупателю: материал оплачен, вот ссылка на скачивание.

Ссылка в письме живёт `DOWNLOAD_LINK_TTL_HOURS`; дальше файл всегда доступен
в кабинете, и письмо говорит об этом прямо — чтобы истёкшая ссылка не
выглядела как пропавшая покупка.
"""

from app.core.config import settings
from app.shared.enums import Locale
from app.shared.letters import Letter, compose_link_letter


def purchase_letter(*, locale: Locale, title: str, url: str, hours: int) -> Letter:
    """Письмо со ссылкой на скачивание оплаченного материала."""
    cabinet = f"{settings.site_url.rstrip('/')}/account?tab=purchases"
    if locale is Locale.EN:
        return compose_link_letter(
            subject=f"Your purchase: {title}",
            preheader="Payment confirmed — the download link is inside.",
            heading="Payment confirmed",
            lead=f"Thank you! «{title}» is yours. The button below downloads the file.",
            button="Download",
            fallback="If the button does not work, open this link:",
            footer=(
                f"The link is valid for {hours} hours. After that the file is always "
                f"available in your account: {cabinet}"
            ),
            url=url,
        )
    return compose_link_letter(
        subject=f"Покупка: {title}",
        preheader="Оплата подтверждена — ссылка на скачивание внутри.",
        heading="Оплата подтверждена",
        lead=f"Спасибо! «{title}» теперь ваш. Кнопка ниже скачивает файл.",
        button="Скачать",
        fallback="Если кнопка не работает, откройте ссылку:",
        footer=(
            f"Ссылка действует {hours} ч. После этого файл всегда доступен "
            f"в кабинете, в разделе «Покупки»: {cabinet}"
        ),
        url=url,
    )
