"""Раздел «Коротко» в заметке: если автор его не написал, его собирает код.

Замер 13 октября: из 57 проваленных за сутки черновиков 8 упали на «нет
раздела „Коротко“» — автор то писал заголовок по-своему («**Коротко**»,
«## Коротко о главном»), то не писал раздела вовсе, хотя те же факты отдавал
отдельным полем `key_facts`. Форма — дело кода: раздел собирается из этого
поля **до** сверки фактов, и вставленное проверяется наравне с остальным
текстом, а неподтверждённое из него удаляется.
"""

import re
from typing import Any, Final

from app.features.news.emit import SUMMARY_TITLE
from app.shared.enums import Locale

#: Сколько фактов нужно разделу (AI-3: три–пять). Меньше — раздел не
#: собирается, и черновик падает на проверке формы, как и прежде.
MIN_FACTS: Final = 3

#: Заголовок раздела, написанный по-своему: другим уровнем, жирным, с
#: двоеточием или с хвостом «о главном». Строка без разметки заголовком
#: считается, только если в ней нет ничего, кроме названия: абзац «Коротко
#: говоря, …» — это текст, а не раздел.
_VARIANT: Final = {
    locale: re.compile(
        rf"^(?:(?:#{{1,4}}\s*|\*\*\s*){re.escape(title)}\b[^\n]*|{re.escape(title)}\s*:?)$",
        re.MULTILINE | re.IGNORECASE,
    )
    for locale, title in SUMMARY_TITLE.items()
}


def with_summary(article: dict[str, Any], locale: Locale) -> dict[str, Any]:
    """Заметка, у которой раздел «Коротко» есть и назван ровно так."""
    body = str(article.get("body_md", ""))
    heading = f"## {SUMMARY_TITLE[locale]}"
    if re.search(rf"^{re.escape(heading)}\s*$", body, re.MULTILINE):
        return article
    variant = _VARIANT[locale].search(body)
    if variant is not None:
        fixed = body[: variant.start()] + heading + body[variant.end() :]
        return {**article, "body_md": fixed}
    facts = [str(fact).strip() for fact in article.get("key_facts") or [] if str(fact).strip()]
    if len(facts) < MIN_FACTS:
        return article
    section = "\n".join([heading, "", *(f"- {fact}" for fact in facts)])
    return {**article, "body_md": _after_first_paragraph(body, section)}


def _after_first_paragraph(body: str, section: str) -> str:
    """Вставляет раздел сразу после первого абзаца, как требует правило 9."""
    blocks = body.strip().split("\n\n")
    if not blocks or blocks[0].lstrip().startswith("#"):
        return f"{section}\n\n{body.strip()}"
    return "\n\n".join([blocks[0], section, *blocks[1:]])
