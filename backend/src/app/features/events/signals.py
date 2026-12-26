"""Сигналы взаимодействия: вес каждого в целевой переменной и как событие ложится в свёртку."""

from collections.abc import Callable

from app.features.events.models import UserPostInteraction
from app.features.events.schemas import EventIn
from app.shared.enums import EventType

# Вклад каждого сигнала в целевую переменную обучения. Явные действия
# (сохранение, заметка, комментарий) весят больше, чем факт открытия.
SIGNAL_WEIGHTS: dict[str, float] = {
    "view": 0.05,
    "scroll": 0.20,
    "completion": 0.25,
    "favorite": 0.20,
    "note": 0.10,
    "comment": 0.10,
    "reaction": 0.05,
    "share": 0.05,
}


def _count_impression(row: UserPostInteraction, _: EventIn) -> None:
    """Показ в выдаче: знаменатель CTR."""
    row.impressions += 1


def _count_click(row: UserPostInteraction, _: EventIn) -> None:
    """Клик по рекомендации: числитель CTR."""
    row.clicks += 1


def _count_view(row: UserPostInteraction, _: EventIn) -> None:
    """Открытие материала."""
    row.views += 1


def _apply_scroll(row: UserPostInteraction, event: EventIn) -> None:
    """Глубина прокрутки и время на странице."""
    if event.scroll_depth is not None:
        row.max_scroll_depth = max(row.max_scroll_depth, event.scroll_depth)
    if event.dwell_seconds is not None:
        row.total_dwell_seconds += event.dwell_seconds


def _mark_completed(row: UserPostInteraction, _: EventIn) -> None:
    """Материал дочитан до конца."""
    row.completed = True
    row.max_scroll_depth = max(row.max_scroll_depth, 1.0)


def _set_favorite(row: UserPostInteraction, _: EventIn) -> None:
    """Материал сохранён в избранное."""
    row.is_favorite = True


def _unset_favorite(row: UserPostInteraction, _: EventIn) -> None:
    """Материал убран из избранного."""
    row.is_favorite = False


def _count_note(row: UserPostInteraction, _: EventIn) -> None:
    """Читатель сохранил фрагмент в заметки."""
    row.notes_count += 1


def _count_comment(row: UserPostInteraction, _: EventIn) -> None:
    """Читатель оставил комментарий."""
    row.comments_count += 1


def _set_reaction(row: UserPostInteraction, event: EventIn) -> None:
    """Какую именно реакцию поставил читатель."""
    if event.payload:
        emoji = event.payload.get("emoji")
        if emoji is not None:
            row.reaction_emoji = str(emoji)


def _mark_shared(row: UserPostInteraction, _: EventIn) -> None:
    """Материалом поделились."""
    row.shared = True


def _mark_leo(row: UserPostInteraction, _: EventIn) -> None:
    """Читатель спрашивал Leo об этом материале."""
    row.asked_leo = True


SIGNAL_HANDLERS: dict[EventType, Callable[[UserPostInteraction, EventIn], None]] = {
    EventType.POST_IMPRESSION: _count_impression,
    EventType.REC_CLICK: _count_click,
    EventType.POST_VIEW: _count_view,
    EventType.POST_SCROLL: _apply_scroll,
    EventType.POST_READ_COMPLETE: _mark_completed,
    EventType.POST_FAVORITE: _set_favorite,
    EventType.POST_UNFAVORITE: _unset_favorite,
    EventType.NOTE_CREATED: _count_note,
    EventType.COMMENT_CREATED: _count_comment,
    EventType.POST_REACTION: _set_reaction,
    EventType.POST_SHARE: _mark_shared,
    EventType.LEO_ASK: _mark_leo,
}
