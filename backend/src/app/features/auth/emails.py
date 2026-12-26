"""Письма аутентификации: код входа и подтверждение адреса.

Вёрстка общая для всего сайта и живёт в `app.shared.letters`: письмо
подтверждения адреса и письмо обратной связи к входу отношения не имеют, а
второй набор шаблонов разъехался бы с первым на первой же правке палитры.

Язык письма определяется языком читателя, а не сервера: русскому пишем
по-русски, английскому — по-английски.
"""

from app.core.config import settings
from app.shared.enums import Locale
from app.shared.letters import Letter, LetterContent, compose


def _minutes(seconds: int) -> int:
    """Срок жизни кода в минутах — как он написан в письме."""
    return max(1, seconds // 60)


def login_code_letter(locale: Locale, code: str) -> Letter:
    """Письмо с кодом входа; им же пользуется «Забыли пароль?».

    Ссылки в письме нет. Прежде рядом с кодом стояли кнопка «Войти» и тот же
    адрес полотном в шесть строк — читателю предлагали выбрать между двумя
    дорогами в один и тот же аккаунт, а письмо начиналось с длинного токена.
    Осталась одна дорога: код переносится глазами и работает везде — на другом
    устройстве, в корпоративной почте, в клиенте, который предзагружает ссылки.
    """
    minutes = _minutes(settings.login_code_ttl_seconds)
    if locale is Locale.EN:
        content = LetterContent(
            subject="Your sign-in code",
            preheader=f"The code works once and expires in {minutes} minutes.",
            heading="Sign in to your account",
            lead=(
                f"Enter the code below on the site: it is valid for {minutes} minutes "
                "and works once. If you did not ask for it, ignore this email — "
                "nobody gets in without the code."
            ),
            code_hint="Sign-in code",
            footer="You received this email because this address was entered on shakhbanov.org.",
        )
    else:
        content = LetterContent(
            subject="Код для входа",
            preheader=f"Код сработает один раз и действует {minutes} минут.",
            heading="Вход в аккаунт",
            lead=(
                f"Введите код ниже на сайте: он действует {minutes} минут и "
                "срабатывает один раз. Если вход запрашивали не вы — просто "
                "удалите письмо: без кода в аккаунт никто не попадёт."
            ),
            code_hint="Код для входа",
            footer="Письмо пришло потому, что этот адрес ввели на shakhbanov.org.",
        )
    return compose(content, None, code)


def welcome_letter(locale: Locale, display_name: str, code: str) -> Letter:
    """Первое письмо после регистрации: приветствие и код подтверждения.

    Ссылки в письме нет намеренно: регистрация подтверждается только кодом.
    Одна дорога вместо двух — читателю нечего выбирать, а нам нечего чинить,
    когда почтовый клиент ломает или предзагружает ссылку.
    """
    minutes = _minutes(settings.login_code_ttl_seconds)
    if locale is Locale.EN:
        content = LetterContent(
            subject="Confirm your email",
            preheader="Enter the code on the site to finish signing up.",
            heading=f"Welcome, {display_name}!",
            lead=(
                "One step left: enter the code below on the site to confirm the "
                f"address. The code is valid for {minutes} minutes."
            ),
            code_hint="Confirmation code",
            footer="If the account is not yours, ignore this email.",
        )
    else:
        content = LetterContent(
            subject="Подтвердите почту",
            preheader="Введите код на сайте — и регистрация завершена.",
            heading=f"Здравствуйте, {display_name}!",
            lead=(
                "Остался один шаг: введите код ниже на сайте, чтобы подтвердить "
                f"адрес. Код действует {minutes} минут."
            ),
            code_hint="Код подтверждения",
            footer="Если аккаунт заводили не вы — просто удалите письмо.",
        )
    return compose(content, None, code)


def oauth_link_code_letter(locale: Locale, code: str, provider_title: str) -> Letter:
    """Код подключения сервиса к аккаунту с той же почтой.

    Письмо называет сервис и действие. Код без объяснения, что им
    подтверждают, — ровно то письмо, по которому шесть цифр диктуют
    постороннему, а здесь ими открывают вход в аккаунт чужим профилем.
    """
    minutes = _minutes(settings.login_code_ttl_seconds)
    if locale is Locale.EN:
        content = LetterContent(
            subject=f"Connect {provider_title} to your account",
            preheader=f"Enter the code to sign in with {provider_title} from now on.",
            heading=f"Connect {provider_title}",
            lead=(
                f"Someone is signing in to shakhbanov.org with {provider_title}, and that "
                "profile uses this address. Enter the code on the site to connect it to "
                f"your account. The code is valid for {minutes} minutes."
            ),
            code_hint="Confirmation code",
            footer=(
                "If it was not you, do not enter the code and do not share it — "
                "nothing is connected without it."
            ),
        )
    else:
        content = LetterContent(
            subject=f"Подключение {provider_title} к аккаунту",
            preheader=f"Введите код, чтобы входить через {provider_title}.",
            heading=f"Подключить {provider_title}",
            lead=(
                f"На shakhbanov.org входят через {provider_title} с профилем, у "
                "которого этот же адрес. Введите код на сайте, чтобы подключить "
                f"сервис к вашему аккаунту. Код действует {minutes} минут."
            ),
            code_hint="Код подтверждения",
            footer=(
                "Если это были не вы, не вводите код и никому его не сообщайте — "
                "без него ничего не подключится."
            ),
        )
    return compose(content, None, code)
