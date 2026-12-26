"""Вёрстка писем сайта: карточка, кнопка, код и цитата.

Модуль общий намеренно. Письма отправляют четыре слайса — вход, рассылка,
обратная связь и кабинет, — и до этого разделения все четверо тянули вёрстку
из слайса аутентификации. Письмо подтверждения адреса не имеет отношения к
входу, а форма обратной связи — тем более; общая вёрстка живёт там, где у неё
нет владельца.

Вёрстка намеренно примитивна: ни сеток, ни медиазапросов, ни внешних стилей —
почтовые клиенты режут всё это по-своему. Остаётся одна колонка с инлайновыми
стилями, зато она одинаково выглядит и в Gmail, и в Почте Mail.ru, и в Outlook.

Цвета и пропорции взяты из дизайн-системы сайта: тёплый фон, карточка со
скруглением, акцентная кнопка-пилюля и заголовок без засечек с плотным
межбуквенным расстоянием. Шрифт Unbounded в письмо не тянем — веб-шрифты
загружает меньшая часть клиентов, и подстановка выглядела бы случайной.
"""

from dataclasses import dataclass
from html import escape

from app.core.config import settings

# --- Палитра дизайн-системы (светлая тема; тёмную почтовые клиенты не дают) ---
BG = "#f1efea"
CARD = "#faf9f7"
TEXT = "#1d1c1a"
ACCENT = "#c67139"
ON_ACCENT = "#ffffff"
DIVIDER = "#e2dfd8"

FONT = "'Helvetica Neue',Helvetica,Arial,'Segoe UI',sans-serif"


def _header() -> str:
    """Знак и адрес сайта по центру над карточкой.

    Прежде здесь стояла строка «shakhbanov.org» текстом и по левому краю.
    Почтовые клиенты узнают в такой строке адрес и превращают её в ссылку
    своим синим подчёркнутым стилем — письмо начиналось с чужого оформления.
    Явная ссылка со своим цветом эту подстановку снимает.

    Знак — PNG: SVG в письмах не показывает почти никто. `alt` пуст
    намеренно: картинки блокируются по умолчанию, и подпись рядом уже
    называет сайт — второе название на её месте выглядело бы ошибкой.
    """
    site = settings.site_url.rstrip("/")
    return (
        f'<p style="margin:0 0 20px;text-align:center;line-height:1">'
        f'<a href="{site}" style="text-decoration:none;color:{TEXT}">'
        f'<img src="{site}/logo-mail.png" width="34" height="33" alt="" '
        f'style="display:inline-block;vertical-align:middle;border:0">'
        f'<span style="display:inline-block;vertical-align:middle;margin-left:10px;'
        f'font-size:12px;letter-spacing:.2em;text-transform:uppercase;'
        f'color:{TEXT};opacity:.55">shakhbanov.org</span></a></p>'
    )


@dataclass(frozen=True, slots=True)
class Letter:
    """Готовое письмо: тема и обе части тела."""

    subject: str
    text: str
    html: str


@dataclass(frozen=True, slots=True)
class LetterContent:
    """Слова письма, отделённые от вёрстки."""

    subject: str
    preheader: str
    heading: str
    lead: str
    code_hint: str
    footer: str
    # Слова кнопки нужны только письмам со ссылкой; в письме регистрации её нет.
    button: str = ""
    fallback: str = ""


def _code_block(content: LetterContent, code: str) -> str:
    """Код крупными разрядными цифрами — его переписывают глазами."""
    spaced = " ".join(code)
    return (
        f'<div style="margin:28px 0 0;padding:18px 20px;border:1px dashed {DIVIDER};'
        f'border-radius:20px;text-align:center">'
        f'<p style="margin:0 0 8px;font-size:12px;letter-spacing:.16em;text-transform:uppercase;'
        f'color:{TEXT};opacity:.55">{content.code_hint}</p>'
        f'<p style="margin:0;font-size:30px;line-height:1.1;font-weight:bold;'
        f'letter-spacing:.24em;color:{TEXT}">{spaced}</p>'
        f"</div>"
    )


def _button_block(content: LetterContent, url: str) -> str:
    """Кнопка и та же ссылка текстом — на случай, если кнопку вырезал клиент."""
    return (
        f'<a href="{url}" style="display:inline-block;padding:16px 34px;border-radius:999px;'
        f'background:{ACCENT};color:{ON_ACCENT};font-size:16px;font-weight:bold;'
        f'text-decoration:none">{content.button}</a>'
        f'<p style="margin:30px 0 8px;font-size:13px;line-height:1.6;color:{TEXT};'
        f'opacity:.55">{content.fallback}</p>'
        f'<p style="margin:0;font-size:13px;line-height:1.6;word-break:break-all">'
        f'<a href="{url}" style="color:{ACCENT};text-decoration:underline">{url}</a></p>'
    )


def card_layout(content: LetterContent, inner: str) -> str:
    """Карточка без блока кода: кицкер, заголовок, абзац и произвольная начинка.

    Начинку задаёт вызывающий: у письма со ссылкой это кнопка, у письма
    с вопросом читателя — сам вопрос. Раскладка при этом одна на всех, иначе
    письма одного отправителя расходились бы по вёрстке на второй же правке.
    """
    return (
        f'<div style="margin:0;padding:0;background:{BG}">'
        f'<div style="display:none;max-height:0;overflow:hidden;opacity:0">'
        f"{content.preheader}</div>"
        f'<div style="padding:32px 16px;font-family:{FONT};color:{TEXT}">'
        f'<div style="max-width:560px;margin:0 auto">'
        f"{_header()}"
        f'<div style="background:{CARD};border:1px solid {DIVIDER};border-radius:28px;'
        f'padding:40px 36px">'
        f'<h1 style="margin:0 0 14px;font-size:30px;line-height:1.15;letter-spacing:-.03em;'
        f'font-weight:bold;color:{TEXT}">{content.heading}</h1>'
        f'<p style="margin:0 0 30px;font-size:16px;line-height:1.65;color:{TEXT};'
        f'opacity:.8">{content.lead}</p>'
        f"{inner}"
        f"</div>"
        f'<p style="margin:22px 8px 0;font-size:12px;line-height:1.6;color:{TEXT};'
        f'opacity:.55">{content.footer}</p>'
        f"</div></div></div>"
    )


def compose_link_letter(
    *,
    subject: str,
    preheader: str,
    heading: str,
    lead: str,
    button: str,
    fallback: str,
    footer: str,
    url: str,
) -> Letter:
    """Письмо с одной кнопкой и без кода — для подтверждений вне входа."""
    content = LetterContent(
        subject=subject,
        preheader=preheader,
        heading=heading,
        lead=lead,
        code_hint="",
        footer=footer,
        button=button,
        fallback=fallback,
    )
    return Letter(
        subject=subject,
        text=f"{heading}\n\n{lead}\n\n{button}: {url}\n\n{footer}\n",
        html=card_layout(content, _button_block(content, url)),
    )


def compose_code_letter(
    *,
    subject: str,
    preheader: str,
    heading: str,
    lead: str,
    code_hint: str,
    footer: str,
    code: str,
) -> Letter:
    """Письмо с одним кодом и без кнопки — для подтверждений вне входа.

    Ссылки здесь нет намеренно. Подтверждение нового адреса и удаление
    аккаунта происходят внутри уже открытого кабинета: код переносится глазами
    в ту же вкладку, а ссылка увела бы читателя в другую и открылась бы у
    любого почтового сканера, который её предзагрузит.
    """
    content = LetterContent(
        subject=subject,
        preheader=preheader,
        heading=heading,
        lead=lead,
        code_hint=code_hint,
        footer=footer,
    )
    return compose(content, None, code)


def _quote_block(text: str) -> str:
    """Чужой текст в письме: рамка, моноширинный шрифт и обязательное экранирование.

    Текст пишет посторонний человек, а читает его почтовый клиент владельца.
    Без `escape` присланная разметка стала бы разметкой письма — от сломанной
    вёрстки до ссылки, притворяющейся нашей.
    """
    safe = escape(text).replace("\n", "<br>")
    return (
        f'<div style="margin:0;padding:18px 20px;border:1px solid {DIVIDER};'
        f'border-radius:20px;background:{BG}">'
        f'<p style="margin:0;font-size:15px;line-height:1.65;color:{TEXT};'
        f'white-space:normal">{safe}</p>'
        f"</div>"
    )


def compose_note_letter(
    *,
    subject: str,
    preheader: str,
    heading: str,
    lead: str,
    footer: str,
    quote: str = "",
) -> Letter:
    """Письмо без кнопки и без кода: сообщение, при желании с чужим текстом."""
    content = LetterContent(
        subject=subject,
        preheader=preheader,
        heading=heading,
        lead=lead,
        code_hint="",
        footer=footer,
    )
    body = f"{quote}\n\n" if quote else ""
    return Letter(
        subject=subject,
        text=f"{heading}\n\n{lead}\n\n{body}{footer}\n",
        html=card_layout(content, _quote_block(quote) if quote else ""),
    )


def _layout(content: LetterContent, url: str | None, code: str) -> str:
    """Та же карточка, начинка которой — кнопка (если есть) и код."""
    button = "" if url is None else _button_block(content, url)
    return card_layout(content, f"{button}{_code_block(content, code)}")


def _plain(content: LetterContent, url: str | None, code: str) -> str:
    """Текстовая часть: та же мысль без вёрстки."""
    link = "" if url is None else f"{content.button}: {url}\n\n"
    return (
        f"{content.heading}\n\n{content.lead}\n\n"
        f"{link}{content.code_hint}: {code}\n\n{content.footer}\n"
    )


def compose(content: LetterContent, url: str | None, code: str) -> Letter:
    """Собирает обе части письма из одного набора слов."""
    return Letter(
        subject=content.subject,
        text=_plain(content, url, code),
        html=_layout(content, url, code),
    )


