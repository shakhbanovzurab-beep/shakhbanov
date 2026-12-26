"""Сообщения владельцу о действиях читателей: регистрация, удаление, комментарий.

Транспорт — `core/telegram.py`; здесь только сборка сообщений. Адресат один,
поэтому и формат у ленты общий: заголовок, кто это сделал, подробности, тег.

В каждом сообщении — кто совершил действие: имя, почта и язык, который
человек выбрал на сайте. Без этого сообщение «новый комментарий» звало
владельца в админку выяснять, кто именно, — а решить, идти ли смотреть,
нужно по самому сообщению. Идентификатора нет намеренно: по нему в
телефоне ничего не найти, а по почте ищет и админка, и почтовый ящик.

Это трансграничная передача персональных данных: серверы Telegram за
пределами РФ. Решение владельца от 13.10.2026; основание и уведомление
Роскомнадзора — в `docs/legal/rkn-cross-border.md`.

Слайсы передают простые значения, а не свои модели: ядро не имеет права
знать про `User` или `Comment`.
"""

from dataclasses import dataclass
from typing import Final

from app.core import telegram
from app.core.config import settings

# Язык — как его выбрал читатель, но словом, а не кодом: в ленте читается
# быстрее, чем `en`.
_LANGUAGES: Final[dict[str, str]] = {"ru": "русский", "en": "английский"}
# Чего нет — того нет: у анонимного пожертвования нет ни имени, ни почты.
_MISSING: Final = "—"


@dataclass(frozen=True, slots=True)
class Person:
    """Кто совершил действие."""

    name: str | None
    email: str | None
    locale: str

    def fields(self) -> list[tuple[str, str]]:
        """Три строки сообщения: имя, почта, язык. Чужой текст экранируется."""
        return [
            ("Имя", telegram.quote(self.name) if self.name else _MISSING),
            ("Почта", telegram.quote(self.email) if self.email else _MISSING),
            ("Язык", _LANGUAGES.get(self.locale) or telegram.quote(self.locale) or _MISSING),
        ]


async def report_new_user(*, person: Person) -> None:
    """Зарегистрировался и подтвердил почту новый читатель.

    Событием считается подтверждение адреса, а не заполнение формы. До
    подтверждения аккаунта для сайта нет — так же на это смотрит вход, — и
    сообщать о каждой незавершённой попытке значило бы звать владельца на
    чужой перебор адресов.
    """
    await telegram.deliver(
        telegram.message("🎉", "Новый пользователь", person.fields(), tag="#регистрация"),
    )


async def report_account_deleted(*, person: Person, comments: int) -> None:
    """Читатель удалил свой аккаунт.

    Число комментариев здесь не ради статистики: они остаются на сайте
    обезличенными, и владелец должен понимать, сколько текста только что
    потеряло автора.
    """
    await telegram.deliver(
        telegram.message(
            "🗑",
            "Аккаунт удалён",
            [*person.fields(), ("Комментариев осталось", str(comments))],
            tag="#удаление",
        ),
    )


async def report_comment(*, person: Person, post_slug: str, pending: bool) -> None:
    """Опубликован новый комментарий.

    Сообщение уходит и о проверенном комментарии, и о том, что ушёл в
    очередь: разница видна первой строкой. Проверенный владельцу интересен,
    а непроверенный требует от него действия.
    """
    mark = "🕓" if pending else "💬"
    title = "Комментарий на проверке" if pending else "Новый комментарий"
    await telegram.deliver(
        telegram.message(
            mark,
            title,
            [
                *person.fields(),
                ("Материал", f"{settings.site_url}/blog/{telegram.quote(post_slug)}"),
            ],
            tag="#комментарий",
        ),
    )


async def report_feedback(*, person: Person) -> None:
    """Читатель задал вопрос через форму «Есть вопрос».

    Сам вопрос приходит владельцу письмом; здесь — кто спросил и знак, что
    письмо есть.
    """
    await telegram.deliver(
        telegram.message(
            "✉️",
            "Вопрос с сайта",
            [*person.fields(), ("Где", "в почте владельца")],
            tag="#вопрос",
        ),
    )


async def report_payment(*, person: Person, kind: str, status: str, amount_rub: str) -> None:
    """Платёж дошёл до итога: оплачен или возвращён."""
    title = "Пожертвование" if kind == "donation" else "Покупка материала"
    await telegram.deliver(
        telegram.message(
            "💳",
            title,
            [
                *person.fields(),
                ("Состояние", telegram.quote(status)),
                ("Сумма", f"{telegram.quote(amount_rub)} ₽"),
            ],
            tag="#платёж",
        ),
    )


async def report_payment_anomaly(*, person: Person, note: str) -> None:
    """Сведение банка не сошлось с заказом: сумма, номер платежа, двойная оплата.

    Такой платёж не двигается и товар не выдаётся — разбирает человек.
    """
    await telegram.deliver(
        telegram.message(
            "⚠️",
            "Платёж требует разбора",
            [*person.fields(), ("Причина", telegram.quote(note))],
            tag="#платёж",
        ),
    )
