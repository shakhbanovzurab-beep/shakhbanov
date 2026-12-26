"""Требования стратегии поиска к материалу — проверка кодом до публикации (G-17).

`docs/seo/STRATEGY.md` описывает, каким обязан быть материал; здесь те его
требования, которые проверяются по файлу. Каждое нарушение несёт номер
требования: отказ публикации называет правило, а не пересказывает его.

Проверка стоит в публикации, а не в подсказках редактору: через `publish_md`
проходит любой материал — написанный человеком, агентом или новостной
машиной, — и обойти её нельзя. Требования о смысле (C-04 — заголовки как
вопросы, C-10 — бриф, EN-03 — английская версия под свою выдачу) кодом не
проверяются: они в чек-листе скилла `publish-post`.

Материалы, опубликованные до появления правила, записаны в базе
`strategy_baseline.json` со своими нарушениями. Им можно только становиться
лучше: новое нарушение отклоняется, исправленное база больше не держит.
"""

import re
from dataclasses import dataclass
from typing import Final

from app.features.posts.md_files import Article, Material
from app.shared.enums import Locale

# C-01: заголовок выдачи и описание. Длиннее — поисковик обрежет сам и там,
# где удобно ему.
SEO_TITLE_MAX: Final = 60
SEO_DESCRIPTION_MAX: Final = 160
# C-03: первый абзац отвечает на главный вопрос, а не разгоняется.
FIRST_PARAGRAPH_MAX_WORDS: Final = 80
# E-13: источников у гайда — не меньше трёх, у остального — хотя бы один.
GUIDE_SOURCES_MIN: Final = 3
SOURCES_MIN: Final = 1


# D-15: рубрика = кластер §9.1, и список рубрик закрыт — новая рубрика
# появляется строкой здесь и в §9.1, а не первой статьёй с новым слагом.
# Порядок строк — порядок разделов на сайте (решение владельца 12.10.2026).
# Слаг — адрес рубрики; у рубрик, где материалы уже есть, это их нынешний
# адрес, чтобы ни один URL не сменился. `guides` — кластер гайдов, для
# которых действует E-13 «не меньше трёх».
@dataclass(frozen=True, slots=True)
class Cluster:
    """Кластер стратегии и рубрика, которая его представляет."""

    name: str
    name_en: str
    guides: bool = False
    # Обложка — требование к статье (§9.2, C-01). У новости её нет: заметку
    # пишет машина по событию, и картинки к ней взять неоткуда (§14).
    needs_cover: bool = True


CLUSTERS: Final[dict[str, Cluster]] = {
    "news": Cluster("Новости", "News", needs_cover=False),
    "analytics": Cluster("Аналитика", "Analytics"),
    "machine-learning": Cluster("Машинное обучение", "Machine Learning"),
    "deep-learning-llm": Cluster("Глубокое обучение и LLM", "Deep Learning and LLMs"),
    "statistics": Cluster("Статистика", "Statistics"),
    "productivity": Cluster("Продуктивность", "Productivity"),
    "probability": Cluster("Теория вероятностей", "Probability Theory"),
    "ab-testing": Cluster("A/B-тестирование", "A/B Testing"),
    "linear-algebra": Cluster("Линейная алгебра", "Linear Algebra"),
    "calculus": Cluster("Математический анализ", "Calculus"),
    "reviews": Cluster("Рецензии", "Reviews"),
    "python": Cluster("Python", "Python", guides=True),
    "sql": Cluster("SQL", "SQL"),
    "deploy": Cluster("Deploy", "Deploy", guides=True),
    "system-design": Cluster("System Design", "System Design"),
    "time-series": Cluster("Временные ряды", "Time Series"),
    "laboratory": Cluster("Лаборатория", "Laboratory"),
    "recommender-systems": Cluster("Рекомендательная система", "Recommender Systems"),
    "uplift-modeling": Cluster("Uplift-моделирование", "Uplift Modeling"),
}


def cluster_position(slug: str) -> int | None:
    """Место рубрики в списке разделов, с единицы; None — рубрики нет в списке."""
    order = list(CLUSTERS)
    return order.index(slug) + 1 if slug in CLUSTERS else None

# L-03: анкор, который не говорит, куда ведёт ссылка.
_EMPTY_ANCHORS: Final = frozenset(
    {
        "тут",
        "здесь",
        "подробнее",
        "по ссылке",
        "ссылка",
        "here",
        "click here",
        "more",
        "read more",
        "link",
    }
)
_LINK: Final = re.compile(r"\[([^\]]+)\]\(([^)\s]+)")
_HEADING: Final = re.compile(r"^(#{1,6})\s", re.MULTILINE)
_FENCE: Final = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.MULTILINE | re.DOTALL)
_WIDGET: Final = re.compile(r"^:::.*?^:::[^\n]*$", re.MULTILINE | re.DOTALL)
_SOURCES: Final = {Locale.RU: "Источники", Locale.EN: "Sources"}
# Строки, которые не абзац прозы: заголовок, таблица, картинка, список,
# цитата, формула, разметка.
_NOT_PROSE: Final = ("#", "|", "!", "<", ">", "-", "*", "$$", "+")


@dataclass(frozen=True, slots=True)
class Violation:
    """Нарушение требования: номер правила и объяснение для отказа."""

    file: str
    rule: str
    message: str

    def __str__(self) -> str:
        return f"{self.file}: [{self.rule}] {self.message}"


def _prose(body: str) -> str:
    return _WIDGET.sub("", _FENCE.sub("", body))


def _first_paragraph(body: str) -> str:
    for block in re.split(r"\n\s*\n", _prose(body)):
        text = block.strip()
        if text and not text.startswith(_NOT_PROSE) and not re.match(r"\d+\.\s", text):
            return text
    return ""


def _section(body: str, title: str) -> str | None:
    """Текст раздела `## title` до следующего `##`, если раздел есть."""
    found = re.search(rf"^##\s+{re.escape(title)}\s*$", body, re.MULTILINE)
    if found is None:
        return None
    rest = body[found.end() :]
    following = re.search(r"^##\s", rest, re.MULTILINE)
    return rest[: following.start()] if following else rest


def _external(target: str) -> bool:
    return target.startswith(("http://", "https://"))


def _meta(article: Article, field: str) -> str:
    return str(article.meta.get(field) or "").strip()


# Проверка версии — пара «номер требования, текст отказа» или None.
Check = tuple[str, str] | None


def _seo_title(article: Article, _: Cluster | None) -> Check:
    if len(_meta(article, "seo_title")) > SEO_TITLE_MAX:
        return "C-01/seo_title", f"seo_title длиннее {SEO_TITLE_MAX} знаков"
    return None


def _seo_description(article: Article, _: Cluster | None) -> Check:
    if len(_meta(article, "seo_description")) > SEO_DESCRIPTION_MAX:
        return "C-01/seo_description", f"seo_description длиннее {SEO_DESCRIPTION_MAX} знаков"
    return None


def _cover_alt(article: Article, cluster: Cluster | None) -> Check:
    if (cluster is None or cluster.needs_cover) and not _meta(article, "cover_alt"):
        return "C-01/cover_alt", "нет cover_alt — описания обложки на языке страницы (I-03)"
    return None


def _headings(article: Article, _: Cluster | None) -> Check:
    levels = [len(mark) for mark in _HEADING.findall(_prose(article.body))]
    if any(level > previous + 1 for previous, level in zip([1, *levels], levels, strict=False)):
        return "C-02/headings", "пропущен уровень заголовка — разделы идут по порядку: ##, ###, …"
    return None


def _first(article: Article, _: Cluster | None) -> Check:
    if len(_first_paragraph(article.body).split()) > FIRST_PARAGRAPH_MAX_WORDS:
        return "C-03/first_paragraph", f"первый абзац длиннее {FIRST_PARAGRAPH_MAX_WORDS} слов"
    return None


def _sources(article: Article, cluster: Cluster | None) -> Check:
    needed = GUIDE_SOURCES_MIN if cluster is not None and cluster.guides else SOURCES_MIN
    title = _SOURCES[article.locale]
    section = _section(article.body, title) or ""
    if len([t for _, t in _LINK.findall(section) if _external(t)]) < needed:
        return (
            "E-13/sources",
            f"раздел «## {title}» должен содержать не меньше {needed} внешних ссылок",
        )
    return None


def _anchors(article: Article, _: Cluster | None) -> Check:
    texts = {text.strip().lower() for text, _ in _LINK.findall(article.body)}
    empty = sorted(texts & _EMPTY_ANCHORS)
    if empty:
        return "L-03/anchors", f"анкор не говорит, куда ведёт ссылка: {', '.join(empty)}"
    return None


_CHECKS: Final = (_seo_title, _seo_description, _cover_alt, _headings, _first, _sources, _anchors)


def article_violations(article: Article, cluster: Cluster | None) -> list[Violation]:
    """Нарушения одной языковой версии."""
    results = (check(article, cluster) for check in _CHECKS)
    return [Violation(article.path.name, *result) for result in results if result is not None]


def material_violations(material: Material) -> list[Violation]:
    """Все нарушения материала: общие поля — у основной версии, текст — у каждой."""
    primary = material.primary
    slug = _meta(primary, "category_slug")
    cluster = CLUSTERS.get(slug)
    found: list[Violation] = []
    if cluster is None:
        allowed = ", ".join(CLUSTERS)
        found.append(
            Violation(
                primary.path.name, "D-15/category", f"рубрика «{slug}» не кластер §9.1: {allowed}"
            )
        )
    else:
        names = (_meta(primary, "category"), _meta(primary, "category_en"))
        if names != (cluster.name, cluster.name_en):
            found.append(
                Violation(
                    primary.path.name,
                    "D-15/category_name",
                    f"у рубрики «{slug}» названия «{cluster.name}» и «{cluster.name_en}»"
                    " (category и category_en)",
                )
            )
    if (cluster is None or cluster.needs_cover) and not _meta(primary, "cover_url"):
        found.append(
            Violation(primary.path.name, "C-01/cover", "нет cover_url — обложки ≥ 1200 px (I-01)")
        )
    for article in material.articles:
        found += article_violations(article, cluster)
    return found
