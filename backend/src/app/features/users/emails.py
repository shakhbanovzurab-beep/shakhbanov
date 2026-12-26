"""Письма кабинета: смена почты, дайджест и извещения о действиях с аккаунтом.

Вёрстка не своя: письма собираются общими помощниками из `app.shared.letters`.
Второй набор шаблонов разъехался бы с первым на первой же правке палитры, а
читатель получал бы от одного сайта письма двух разных дизайнов.

Правило здесь одно и оно важнее вёрстки: о каждом действии с аккаунтом
узнаёт **прежний** адрес. Смена почты, смена пароля и выход со всех устройств
— это ровно то, что делает угонщик, закрепляясь в чужом аккаунте, и
единственное, что превращает захват в замеченный захват, — письмо, ушедшее
туда, куда угонщик уже не смотрит.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from html import escape

from app.core.config import settings
from app.shared.enums import Locale
from app.shared.letters import (
    DIVIDER,
    TEXT,
    Letter,
    LetterContent,
    card_layout,
    compose_code_letter,
    compose_note_letter,
)


def _minutes(seconds: int) -> int:
    """Срок жизни кода в минутах — как он написан в письме."""
    return max(1, seconds // 60)


def email_change_code_letter(locale: Locale, code: str, ttl_seconds: int) -> Letter:
    """Код на **новый** адрес: он и доказывает, что адрес принадлежит читателю."""
    minutes = _minutes(ttl_seconds)
    if locale == Locale.EN:
        return compose_code_letter(
            subject="Confirm your new email address",
            preheader="Code to confirm the new address",
            heading="Confirm the new address",
            lead=(
                "You asked to move your shakhbanov.org account to this address. "
                f"Enter the code in your account settings — it is valid for {minutes} minutes."
            ),
            code_hint="Confirmation code",
            footer=(
                "If it was not you, ignore this letter: without the code "
                "nothing changes, and the old address stays in place."
            ),
            code=code,
        )
    return compose_code_letter(
        subject="Подтвердите новый адрес почты",
        preheader="Код подтверждения нового адреса",
        heading="Подтвердите новый адрес",
        lead=(
            "Вы попросили перенести аккаунт shakhbanov.org на этот адрес. "
            f"Введите код в настройках профиля — он действует {minutes} минут."
        ),
        code_hint="Код подтверждения",
        footer=(
            "Если это были не вы, просто не отвечайте на письмо: без кода "
            "ничего не изменится, прежний адрес останется прежним."
        ),
        code=code,
    )


def email_change_started_letter(locale: Locale, new_email: str) -> Letter:
    """Предупреждение на **старый** адрес: смена начата."""
    if locale == Locale.EN:
        return compose_note_letter(
            subject="Someone started changing your email",
            preheader="Your account email is being changed",
            heading="Your account email is being changed",
            lead=(
                "A request to move your shakhbanov.org account to another address "
                "has just been made. Until the new address is confirmed, this one "
                "still signs you in."
            ),
            footer=(
                "Was that not you? Sign in and cancel the change in your account, "
                f"then change your password. New address: {new_email}"
            ),
            quote=new_email,
        )
    return compose_note_letter(
        subject="Начата смена почты в аккаунте",
        preheader="Адрес аккаунта меняют",
        heading="Начата смена адреса аккаунта",
        lead=(
            "Кто-то попросил перенести аккаунт shakhbanov.org на другой адрес. "
            "Пока новый адрес не подтверждён, вход по-прежнему идёт на этот."
        ),
        footer=(
            "Это были не вы? Войдите и отмените смену в кабинете, а затем "
            "смените пароль."
        ),
        quote=new_email,
    )


def email_changed_letter(locale: Locale, new_email: str) -> Letter:
    """Извещение на **старый** адрес: смена завершена."""
    if locale == Locale.EN:
        return compose_note_letter(
            subject="Your account email has changed",
            preheader="The account now signs in with another address",
            heading="The account email has changed",
            lead=(
                "From now on your shakhbanov.org account signs in with the address below. "
                "This one no longer opens it."
            ),
            footer=f"Was that not you? Write to {settings.smtp_from_email} right away.",
            quote=new_email,
        )
    return compose_note_letter(
        subject="Адрес аккаунта изменён",
        preheader="Аккаунт теперь открывается другим адресом",
        heading="Адрес аккаунта изменён",
        lead=(
            "Аккаунт shakhbanov.org теперь открывается адресом ниже. "
            "Этот адрес больше не открывает его."
        ),
        footer=f"Это были не вы? Напишите нам на {settings.smtp_from_email} прямо сейчас.",
        quote=new_email,
    )


def password_changed_letter(locale: Locale) -> Letter:
    """Извещение о смене пароля: уходит на адрес аккаунта."""
    if locale == Locale.EN:
        return compose_note_letter(
            subject="Your password has changed",
            preheader="The account password was changed",
            heading="The password has changed",
            lead=(
                "The password of your shakhbanov.org account was just changed, "
                "and every other session was signed out."
            ),
            footer=f"Was that not you? Write to {settings.smtp_from_email} right away.",
        )
    return compose_note_letter(
        subject="Пароль аккаунта изменён",
        preheader="Пароль аккаунта только что сменили",
        heading="Пароль изменён",
        lead=(
            "Пароль аккаунта shakhbanov.org только что сменили, "
            "а все остальные сессии завершены."
        ),
        footer=f"Это были не вы? Напишите нам на {settings.smtp_from_email} прямо сейчас.",
    )


def account_delete_code_letter(locale: Locale, code: str, ttl_seconds: int) -> Letter:
    """Код на удаление аккаунта — для тех, у кого нет пароля."""
    minutes = _minutes(ttl_seconds)
    if locale == Locale.EN:
        return compose_code_letter(
            subject="Code to delete your account",
            preheader="Confirm deleting your account",
            heading="Confirm deleting your account",
            lead=(
                "You are about to delete your shakhbanov.org account. Deletion cannot "
                f"be undone. The code is valid for {minutes} minutes."
            ),
            code_hint="Deletion code",
            footer="If it was not you, ignore this letter — nothing is deleted without the code.",
            code=code,
        )
    return compose_code_letter(
        subject="Код для удаления аккаунта",
        preheader="Подтвердите удаление аккаунта",
        heading="Подтвердите удаление аккаунта",
        lead=(
            "Вы собираетесь удалить аккаунт shakhbanov.org. Отменить удаление "
            f"будет нельзя. Код действует {minutes} минут."
        ),
        code_hint="Код удаления",
        footer="Если это были не вы, не вводите код — без него ничего не удаляется.",
        code=code,
    )


def email_change_confirm_letter(locale: Locale, code: str, ttl_seconds: int) -> Letter:
    """Код на **текущий** адрес: им читатель без пароля подтверждает, что это он.

    Отличается от письма с кодом на новый адрес адресатом и смыслом. Тот код
    доказывает владение новым ящиком; этот — что смену затеял владелец
    аккаунта, а не тот, кому досталась его открытая вкладка.
    """
    minutes = _minutes(ttl_seconds)
    if locale == Locale.EN:
        return compose_code_letter(
            subject="Code to change your account email",
            preheader="Confirm that the email change is yours",
            heading="Confirm the email change",
            lead=(
                "Someone is changing the email of your shakhbanov.org account. "
                f"If that is you, enter the code in your account — it is valid for {minutes} "
                "minutes."
            ),
            code_hint="Confirmation code",
            footer=(
                "If it was not you, do not enter the code and change your password: "
                "someone has access to your open session."
            ),
            code=code,
        )
    return compose_code_letter(
        subject="Код для смены почты в аккаунте",
        preheader="Подтвердите, что смену почты затеяли вы",
        heading="Подтвердите смену почты",
        lead=(
            "Кто-то меняет адрес аккаунта shakhbanov.org. Если это вы, введите "
            f"код в кабинете — он действует {minutes} минут."
        ),
        code_hint="Код подтверждения",
        footer=(
            "Если это были не вы, не вводите код и смените пароль: у кого-то "
            "есть доступ к вашей открытой сессии."
        ),
        code=code,
    )


def reply_letter(
    locale: Locale,
    *,
    actor: str,
    post_title: str,
    excerpt: str,
    url: str,
) -> Letter:
    """Письмо об ответе на комментарий."""
    if locale == Locale.EN:
        return compose_note_letter(
            subject=f"{actor} replied to your comment",
            preheader=f"A reply under «{post_title}»",
            heading=f"{actor} replied to you",
            lead=f"Under «{post_title}»:",
            footer=f"Open the thread: {url} — you can turn these letters off in your account.",
            quote=excerpt,
        )
    return compose_note_letter(
        subject=f"{actor} ответил на ваш комментарий",
        preheader=f"Ответ под материалом «{post_title}»",
        heading=f"{actor} вам ответил",
        lead=f"Под материалом «{post_title}»:",
        footer=f"Открыть обсуждение: {url} — отключить такие письма можно в кабинете.",
        quote=excerpt,
    )


@dataclass(frozen=True, slots=True)
class DigestEntry:
    """Один материал в письме дайджеста."""

    title: str
    lead: str
    url: str
    meta: str


def digest_letter(
    locale: Locale,
    *,
    name: str,
    entries: Sequence[DigestEntry],
    unsubscribe_url: str,
) -> Letter:
    """Еженедельное письмо со списком новых материалов.

    Ссылка отписки живёт в подвале и в заголовке `List-Unsubscribe`. Без неё
    письмо, от которого нельзя отписаться одним нажатием, отписывают кнопкой
    «спам» — и следом перестают доходить письма подтверждения адреса и входа.
    """
    heading = f"Привет, {name}" if locale == Locale.RU else f"Hi, {name}"
    lead = (
        "Что вышло за неделю на shakhbanov.org."
        if locale == Locale.RU
        else "What came out this week on shakhbanov.org."
    )
    footer = (
        f"Отписаться от дайджеста: {unsubscribe_url}"
        if locale == Locale.RU
        else f"Unsubscribe from the digest: {unsubscribe_url}"
    )
    subject = "Письмо из лаборатории" if locale == Locale.RU else "Letter from the lab"

    content = LetterContent(
        subject=subject,
        preheader=entries[0].title if entries else lead,
        heading=heading,
        lead=lead,
        code_hint="",
        footer=footer,
    )
    body = "".join(_digest_entry_block(entry) for entry in entries)
    plain = "\n\n".join(f"{entry.title}\n{entry.meta}\n{entry.url}" for entry in entries)
    return Letter(
        subject=subject,
        text=f"{heading}\n\n{lead}\n\n{plain}\n\n{footer}\n",
        html=card_layout(content, body),
    )


def _digest_entry_block(entry: DigestEntry) -> str:
    """Один материал: заголовок-ссылка, лид и строка метаданных."""
    return (
        f'<div style="margin:0 0 22px;padding:0 0 22px;border-bottom:1px solid {DIVIDER}">'
        f'<a href="{entry.url}" style="display:block;margin:0 0 6px;font-size:19px;'
        f'line-height:1.25;font-weight:bold;color:{TEXT};text-decoration:none">'
        f"{escape(entry.title)}</a>"
        f'<p style="margin:0 0 8px;font-size:15px;line-height:1.6;color:{TEXT};opacity:.75">'
        f"{escape(entry.lead)}</p>"
        f'<p style="margin:0;font-size:13px;color:{TEXT};opacity:.55">'
        f"{escape(entry.meta)}</p>"
        f"</div>"
    )
