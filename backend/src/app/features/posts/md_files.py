"""Материал-файл: заголовок, языковые версии, пара файлов одного материала и его адрес."""

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Final

import yaml

# Реестр моделей: без него SQLAlchemy не связывает отношения между слайсами.
from app import models as _models  # noqa: F401
from app.shared.enums import Locale
from app.shared.paths import article_path

# Каталог материалов. Путь относительный: в репозитории он существует под
# этим именем, а в контейнере тот же каталог монтируется и передаётся явно.
DEFAULT_CONTENT_DIR: Final = Path("content/posts")


# Разделитель front matter. Файл начинается им же, поэтому кусков ровно три:
# пустой, заголовок и тело.
_PARTS: Final = 3


_EN_SUFFIX: Final = ".en.md"


_RU_SUFFIX: Final = ".md"


@dataclass(frozen=True, slots=True)
class Article:
    """Один файл: разобранный заголовок, тело и язык версии."""

    path: Path
    meta: dict[str, Any]
    body: str
    locale: Locale

    @property
    def slug(self) -> str:
        """Адрес этой языковой версии."""
        return str(self.meta.get("slug") or "")

    @property
    def title(self) -> str:
        """Заголовок версии."""
        return str(self.meta.get("title") or "")

    @property
    def updated(self) -> date | None:
        """Дата содержательной правки или `None`, если поле не разбирается."""
        return as_date(self.meta.get("updated"))

    @property
    def redirects(self) -> list[str]:
        """Прежние адреса этой версии в том виде, как их написали в файле."""
        raw = self.meta.get("redirect_from") or []
        return [str(item) for item in raw] if isinstance(raw, list) else [str(raw)]


@dataclass(frozen=True, slots=True)
class Material:
    """Материал целиком: все его языковые версии и общий опознаватель."""

    identifier: str
    articles: tuple[Article, ...]

    @property
    def primary(self) -> Article:
        """Версия, задающая адрес материала и его раздел: русская, если есть."""
        for article in self.articles:
            if article.locale == Locale.RU:
                return article
        return self.articles[0]

    def of(self, locale: Locale) -> Article | None:
        """Версия на нужном языке, если её файл существует."""
        for article in self.articles:
            if article.locale == locale:
                return article
        return None


class DraftError(ValueError):
    """Файл ещё не материал: заголовка в нём нет.

    Отдельный тип нужен обходу каталога: черновик в работе — не повод
    отказать в публикации всем остальным, а вот названный руками файл без
    заголовка — именно отказ.
    """


def read_front_matter(path: Path) -> tuple[dict[str, Any], str]:
    """Разбирает файл на заголовок и тело.

    Тело возвращается без ведущих пустых строк: они попали бы в Markdown
    первым абзацем и сдвинули бы оглавление.
    """
    raw = path.read_text(encoding="utf-8")
    parts = raw.split("---", _PARTS - 1)
    if len(parts) < _PARTS or parts[0].strip():
        raise DraftError(f"{path.name}: нет front matter в начале файла")
    meta = yaml.safe_load(parts[1])
    if not isinstance(meta, dict):
        raise DraftError(f"{path.name}: front matter не является набором полей")
    return meta, parts[2].strip() + "\n"


def locale_of(path: Path) -> Locale:
    """Язык версии по имени файла: `имя.en.md` — английская, иначе русская."""
    return Locale.EN if path.name.endswith(_EN_SUFFIX) else Locale.RU


def load(path: Path) -> Article:
    """Читает файл в языковую версию материала."""
    meta, body = read_front_matter(path)
    return Article(path=path, meta=meta, body=body, locale=locale_of(path))


def as_date(value: object) -> date | None:
    """Дату — из даты, из строки `ГГГГ-ММ-ДД` или ниоткуда."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def _base_of(path: Path) -> Path:
    """Общее имя пары файлов: `имя.en.md` и `имя.md` дают одно и то же."""
    name = path.name
    stem = name[: -len(_EN_SUFFIX)] if name.endswith(_EN_SUFFIX) else name.removesuffix(_RU_SUFFIX)
    return path.with_name(stem)


def _identifier(articles: tuple[Article, ...]) -> str:
    """Опознаватель материала: слаг русской версии, а у одинокой английской — `post`.

    Он же `posts.slug`: адрес в путях API, в тегах кэша и в ссылках писем.
    Английская версия его не задаёт — она на него ссылается.
    """
    for article in articles:
        if article.locale == Locale.RU:
            return article.slug
    english = articles[0]
    return str(english.meta.get("post") or english.slug)


def _material(base: Path) -> Material:
    """Собирает материал из файлов, лежащих рядом под общим именем."""
    articles = tuple(
        load(base.with_name(base.name + suffix))
        for suffix in (_RU_SUFFIX, _EN_SUFFIX)
        if base.with_name(base.name + suffix).exists()
    )
    if not articles:
        raise ValueError(f"{base.name}: файла материала нет")
    return Material(identifier=_identifier(articles), articles=articles)


def _bases(paths: list[Path]) -> list[Path]:
    """Общие имена материалов в порядке появления, по одному на пару файлов."""
    bases: dict[Path, None] = {}
    for path in paths:
        bases[_base_of(path)] = None
    return list(bases)


def collect(paths: list[Path]) -> list[Material]:
    """Группирует файлы в материалы, подбирая соседнюю языковую версию.

    Названный файл тянет за собой пару не из вежливости: правка заменяет
    набор переводов целиком, поэтому публикация одной версии без второй
    удалила бы вторую.
    """
    return [_material(base) for base in _bases(paths)]


def sift(paths: list[Path]) -> tuple[list[Material], list[str]]:
    """То же, но черновик не отменяет публикацию остальных, а называется вслух."""
    materials, skipped = [], []
    for base in _bases(paths):
        try:
            materials.append(_material(base))
        except DraftError as exc:
            skipped.append(str(exc))
    return materials, skipped


def public_path(locale: Locale, slug: str, category_slug: str | None = None) -> str:
    """Адрес страницы: английская версия живёт под префиксом языка, новость — в `/news`."""
    return article_path(locale, slug, category_slug)


def category_of(material: Material) -> str | None:
    """Рубрика материала: она одна на обе версии и записана у основной."""
    return str(material.primary.meta.get("category_slug") or "") or None


def slug_for(material: Material, article: Article) -> str:
    """Адрес версии: свой, а у основной — опознаватель материала."""
    return article.slug or material.identifier
