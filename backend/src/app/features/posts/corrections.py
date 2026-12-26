"""Опровержение материала (N-02): из файла — в базу — на страницу.

Статья с ошибкой не удаляется. Она получает блок над текстом — дата, что было
неверно, что верно — и `correction` в разметке, а страница остаётся по своему
адресу (CLAUDE.md §6.2). Тихое удаление хуже самой ошибки: оно лишает
читателя возможности узнать, что его ввели в заблуждение.

Опровержение пишется в файл, как и всё остальное, — у каждой языковой версии
своё, на её языке:

```yaml
correction:
  date: 2026-10-15
  wrong: "Модель доступна всем пользователям."
  right: "Модель доступна только в API для корпоративных клиентов."
```

Новостная машина опровержение замечает сама (`news/monitor.py`) и зовёт
человека; блок в файл дописывает он, и выходит он обычной публикацией.
"""

from typing import Final

from pydantic import ValidationError

from app.features.posts.md_files import Article, as_date
from app.features.posts.models import PostTranslation
from app.features.posts.schemas import CORRECTION_MAX, Correction

#: Поле front matter.
FIELD: Final = "correction"

_KEYS: Final = frozenset({"date", "wrong", "right"})


def correction_of(article: Article) -> Correction | None:
    """Опровержение из файла; None — его нет или оно записано неверно.

    Неверная запись здесь не отказ: отказ с номером требования даёт
    `correction_problems`, и до публикации такой файл не доходит.
    """
    raw = article.meta.get(FIELD)
    if not isinstance(raw, dict):
        return None
    on = as_date(raw.get("date"))
    if on is None:
        return None
    try:
        return Correction(
            on=on,
            wrong=str(raw.get("wrong") or "").strip(),
            right=str(raw.get("right") or "").strip(),
        )
    except ValidationError:
        return None


def correction_problems(article: Article) -> list[str]:
    """Что не так с опровержением в файле — с номером требования."""
    raw = article.meta.get(FIELD)
    if raw is None:
        return []
    name = article.path.name
    if not isinstance(raw, dict) or set(raw) != _KEYS:
        return [f"{name}: [N-02] {FIELD} — ровно три поля: date, wrong, right"]

    found = []
    on = as_date(raw.get("date"))
    if on is None:
        found.append(f"{name}: [N-02] {FIELD}.date — дата в виде ГГГГ-ММ-ДД")
    for key in ("wrong", "right"):
        text = str(raw.get(key) or "").strip()
        if not text:
            found.append(f"{name}: [N-02] {FIELD}.{key} — пусто")
        elif len(text) > CORRECTION_MAX:
            found.append(f"{name}: [N-02] {FIELD}.{key} длиннее {CORRECTION_MAX} знаков")
    updated = article.updated
    if on is not None and updated is not None and updated < on:
        # Опровержение меняет то, что читатель видит, — это правка текста, и
        # `dateModified` обязан её показать (C-23).
        found.append(f"{name}: [N-02] updated раньше даты опровержения — сдвиньте updated")
    return found


def stored_correction(translation: PostTranslation) -> Correction | None:
    """Опровержение, записанное у языковой версии; None — его нет."""
    if (
        translation.correction_on is None
        or not translation.correction_wrong
        or not translation.correction_right
    ):
        return None
    return Correction(
        on=translation.correction_on,
        wrong=translation.correction_wrong,
        right=translation.correction_right,
    )
