"""Проверка заголовка материала до записи: поля, даты, текст, пара версий, переезды адреса."""

import re
from datetime import UTC, datetime
from typing import Final

# Реестр моделей: без него SQLAlchemy не связывает отношения между слайсами.
from app import models as _models  # noqa: F401
from app.features.posts.corrections import correction_problems
from app.features.posts.md_files import (
    Article,
    Material,
    as_date,
    category_of,
    public_path,
    slug_for,
)
from app.features.posts.md_links import link_problems
from app.features.posts.schemas import SEO_DESCRIPTION_MAX
from app.features.posts.strategy_baseline import strategy_debt, strategy_problems
from app.features.seo.redirects import normalize_path
from app.shared.enums import Locale
from app.shared.seo_text import LEAD_MAX
from app.shared.slugs import slugify_title

# Поля, без которых страница выйдет неполной: у каждой языковой версии свои
# заголовок выдачи, описание и превью для соцсетей. Пустое поле здесь — это
# не «останется по умолчанию», а «выдача сама придумает, чем заполнить».
_REQUIRED: Final = (
    "title",
    "slug",
    "lead",
    "updated",
    "seo_title",
    "seo_description",
    "seo_keywords",
    "og_title",
    "og_description",
)


# Поля материала целиком, а не языковой версии: раздел один на обе.
_REQUIRED_PRIMARY: Final = ("category", "category_slug")


_SLUG_RE: Final = re.compile(r"^[a-z0-9-]+$")


# Мягкие границы выдачи: длиннее — поисковик обрежет сам и обрежет там, где
# удобно ему. Это совет, а не отказ: заголовок под конкретный запрос имеет
# право быть длинным.
_SEO_TITLE_ADVICE: Final = 60


# Ниже двух разделов материал не структурирован: оглавление собирается из
# `##`, и без них статья едет на сайт сплошным полотном.
_MIN_SECTIONS: Final = 2


def _field_problems(article: Article) -> list[str]:
    """Обязательные поля и их форма."""
    name = article.path.name
    required = _REQUIRED + (_REQUIRED_PRIMARY if article.locale == Locale.RU else ())
    found = [f"{name}: нет поля «{field}»" for field in required if not article.meta.get(field)]

    slug = article.slug
    if slug and not _SLUG_RE.match(slug):
        found.append(f"{name}: адрес «{slug}» — только строчная латиница, цифры и дефис")

    declared = article.meta.get("locale")
    if declared is not None and str(declared) != article.locale.value:
        found.append(
            f"{name}: поле locale — «{declared}», а имя файла обещает «{article.locale.value}»",
        )

    if article.locale == Locale.EN and article.meta.get("category_slug"):
        found.append(f"{name}: раздел задаётся у русской версии, он один на весь материал")

    lead = str(article.meta.get("lead") or "")
    if len(lead) > LEAD_MAX:
        found.append(f"{name}: lead {len(lead)} знаков — предел {LEAD_MAX}")

    description = str(article.meta.get("seo_description") or "")
    if len(description) > SEO_DESCRIPTION_MAX:
        found.append(
            f"{name}: seo_description длиннее {SEO_DESCRIPTION_MAX} знаков — "
            "выдача обрежет его сама",
        )
    return found + _date_problems(article)


def _date_problems(article: Article) -> list[str]:
    """Дата правки: разбирается и не из будущего."""
    name = article.path.name
    raw = article.meta.get("updated")
    if raw is None:
        return []
    updated = as_date(raw)
    if updated is None:
        return [f"{name}: updated «{raw}» — не дата вида ГГГГ-ММ-ДД"]
    if updated > datetime.now(UTC).date():
        return [f"{name}: updated {updated.isoformat()} — дата из будущего"]
    return []


def _body_problems(article: Article) -> list[str]:
    """Текст: заголовок первого уровня не дублируется, разделы есть."""
    name = article.path.name
    found = []
    if article.body.startswith("# "):
        found.append(f"{name}: заголовок первого уровня в теле — его даёт поле title")
    if len(re.findall(r"^## ", article.body, flags=re.MULTILINE)) < _MIN_SECTIONS:
        found.append(
            f"{name}: меньше {_MIN_SECTIONS} разделов «##» — оглавлению не из чего собраться",
        )
    return found


def _pair_problems(material: Material) -> list[str]:
    """Связь языковых версий и правило §5.1 об английском адресе."""
    english = material.of(Locale.EN)
    russian = material.of(Locale.RU)
    if english is None:
        return []

    found = []
    declared = str(english.meta.get("post") or "")
    if russian is not None:
        if not declared:
            found.append(f"{english.path.name}: нет поля post — версия не привязана к материалу")
        elif declared != russian.slug:
            found.append(
                f"{english.path.name}: post — «{declared}», "
                f"а русская версия живёт по «{russian.slug}»",
            )
        # Транслитерация русского заголовка в англоязычной выдаче не значит
        # ничего: это набор букв без ключевого слова и без темы.
        if english.slug and english.slug == slugify_title(russian.title, Locale.RU):
            found.append(
                f"{english.path.name}: адрес «{english.slug}» — транслитерация русского заголовка; "
                "английской версии нужен адрес из английских слов",
            )
    return found


def _redirect_problems(material: Material) -> list[str]:
    """Прежние адреса: путь от корня, без совпадения с нынешним."""
    found = []
    for article in material.articles:
        target = public_path(article.locale, slug_for(material, article), category_of(material))
        for raw in article.redirects:
            if not raw.startswith("/"):
                found.append(f"{article.path.name}: redirect_from «{raw}» — нужен путь от корня")
                continue
            if normalize_path(raw) == target:
                found.append(
                    f"{article.path.name}: redirect_from «{raw}» совпадает с нынешним адресом",
                )
    return found


def problems(material: Material) -> list[str]:
    """Всё, что мешает опубликовать материал, одним списком.

    Проблемы собираются целиком, а не по первой: публикующий должен увидеть
    весь список сразу, а не чинить заголовок по одной строке за запуск.
    """
    found: list[str] = []
    for article in material.articles:
        found += _field_problems(article)
        found += correction_problems(article)
        found += _body_problems(article)
        found += link_problems(article)
    found += strategy_problems(material)
    return found + _pair_problems(material) + _redirect_problems(material)


def advice(material: Material) -> list[str]:
    """Замечания, которые не мешают публикации: прощённый долг стратегии.

    Пределы заголовка и описания выдачи стали требованием C-01 и проверяются
    в `md_strategy`; у старых материалов их нарушение — долг из базы, и он
    печатается при каждой проверке, чтобы не забыться.
    """
    return strategy_debt(material)


def collisions(materials: list[Material]) -> list[str]:
    """Адреса, за которые в одном запуске спорят два материала."""
    seen: dict[str, str] = {}
    found = []
    for material in materials:
        for article in material.articles:
            owner = seen.get(article.slug)
            if owner is not None and owner != material.identifier:
                found.append(f"адрес «{article.slug}» занят сразу двумя материалами")
            seen[article.slug] = material.identifier
    return found
