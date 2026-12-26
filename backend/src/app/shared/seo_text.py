"""Описание материала для выдачи: первые законченные предложения прозы, без заголовков и кода."""

import re

from app.shared.content import TAG_RE

# Блочные теги: между ними текст обязан разрываться. Замена всех тегов на
# пробел склеивала заголовок с первым предложением — «…куда крутить ручки
# Возьмите любую обученную модель», — и такая склейка уезжала в описание
# страницы как готовая фраза.
_BLOCK_BOUNDARY_RE = re.compile(
    r"</?(?:h[1-6]|p|div|li|ul|ol|tr|td|th|blockquote|pre|section|article|br|hr)\b[^>]*>",
    re.IGNORECASE,
)


_HEADING_BLOCK_RE = re.compile(r"<h[1-6]\b", re.IGNORECASE)


# Конец предложения: точка, восклицательный, вопросительный или многоточие.
_SENTENCE_END_RE = re.compile(r"[.!?…]")


# Ниже этой доли лимита обрыв по предложению даёт слишком короткое описание —
# лучше честно обрезать по слову и поставить многоточие.
_MIN_SENTENCE_FILL = 0.5


# Сколько символов описания видит выдача. Всё сверх этого поисковик обрежет
# сам, и обрежет там, где ему удобно, а не там, где кончается мысль.
SEO_DESCRIPTION_LIMIT = 160


# Предел лида в знаках. Лид стоит под заголовком первого экрана главной и в
# карточках ленты: лид в пять предложений растягивал первый экран так, что
# кнопка «Читать» уходила за сгиб. Двести знаков — три строки героя главной.
# Предел жёсткий: публикация и автор новостей его не превышают.
LEAD_MAX = 200


def _prose_blocks(html: str) -> list[str]:
    """Текстовые блоки материала без заголовков.

    Заголовок — не начало описания: он не предложение и в паре с первой
    фразой тела читается как обрывок. Описание собирается из прозы.
    """
    marked = _BLOCK_BOUNDARY_RE.sub("\n", _HEADING_BLOCK_RE.sub("\n<!--h-->\n<h", html))
    blocks: list[str] = []
    heading = False
    for raw in marked.split("\n"):
        if "<!--h-->" in raw:
            heading = True
            continue
        block = " ".join(TAG_RE.sub(" ", raw).split())
        if not block:
            continue
        if heading:
            # Пропускается ровно один блок — текст самого заголовка.
            heading = False
            continue
        blocks.append(block)
    return blocks


def seo_description(html: str, limit: int = SEO_DESCRIPTION_LIMIT) -> str:
    """Описание страницы для выдачи: целые предложения из первых абзацев.

    Три правила, каждое из которых прежде нарушалось:

    * между блоками стоит разрыв, поэтому заголовок не склеивается с телом;
    * заголовки в описание не попадают вовсе;
    * обрыв идёт по границе предложения, а не по счётчику символов, — и
      только если предложение не находится, по границе слова с многоточием.
    """
    text = " ".join(_prose_blocks(html))
    if not text:
        return ""
    if len(text) <= limit:
        return text

    window = text[: limit + 1]
    ends = [match.end() for match in _SENTENCE_END_RE.finditer(window)]
    if ends and ends[-1] >= limit * _MIN_SENTENCE_FILL:
        return window[: ends[-1]].strip()
    return window[:limit].rsplit(" ", 1)[0] + "…"
