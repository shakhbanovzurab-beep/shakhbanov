"""Сборка событий: дешёвый отсев кандидата до единого обращения к модели."""

from datetime import datetime
from typing import Final

from app.features.news.filters import WORST_TIER, from_future, too_old, topic_of
from app.features.news.models import NewsCandidate

#: Причины, по которым кандидат не отсеивается, а ждёт. Состояние у него
#: остаётся прежним, и следующий прогон посмотрит на него заново.
WAITING: Final = ("embargoed", "unread")


def _source_verdict(candidate: NewsCandidate) -> str | None:
    """Причина отказа, которую видно по источнику, а не по тексту."""
    if candidate.source.trust.blacklisted_at is not None:
        return "source_blacklisted"
    return "source_tier" if candidate.source.tier >= WORST_TIER else None


def _date_verdict(candidate: NewsCandidate, now: datetime) -> str | None:
    """Причина, которую видно по дате."""
    if from_future(candidate.published_at, now):
        # Не отказ по существу: скорее всего эмбарго. Кандидат подождёт своей
        # даты и вернётся в отбор самой свежей новостью дня.
        return "embargoed"
    return "stale" if too_old(candidate.published_at, now) else None


def triage(candidate: NewsCandidate, now: datetime) -> str | None:
    """Причина отказа или None, если кандидат идёт дальше.

    Ни одного обращения к модели: всё решается по тому, что уже есть в строке.
    Здесь отваливается основная часть найденного, и в этом смысл порядка —
    дорогое считается только для выживших.
    """
    verdict = _source_verdict(candidate)
    if verdict is not None:
        return verdict
    if candidate.summary is None:
        # Кандидата ещё не читали. У находки из карты сайта заголовок взят из
        # адреса — «claude corps» вместо «Introducing Claude Corps», — и судить
        # по нему о теме значит отсеять материал за то, что мы его не открыли.
        return "unread"
    if topic_of(f"{candidate.title} {candidate.summary}") is None:
        return "off_topic"
    return _date_verdict(candidate, now)
