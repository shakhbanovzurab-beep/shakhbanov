"""Решение по присланному комментарию: пускать ли его дальше формы.

Слоя два, и они отвечают за разное. Быстрые эвристики размечают комментарий
для очереди премодерации — они дешёвые, предсказуемые и работают всегда.
Отказ читателю выносит гардрейл (`app.shared.moderation`): у него на порядок
меньше ложных срабатываний, а причину отказа можно назвать вслух.

Эвристики не отклоняют ничего, пока гардрейл отвечает. Иначе получилось бы
два независимых источника отказа с разными правилами: аргументированную
критику со ссылкой отклонял бы счётчик рекламных маркеров, а объяснить
читателю, что именно он нарушил, было бы нечем.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from app.core.logging import get_logger
from app.shared.moderation import ContentGuard

log = get_logger(__name__)

_URL_RE: Final = re.compile(r"https?://\S+|\b\w+\.(?:ru|com|net|org|io|me)\b", re.IGNORECASE)
_CONTACT_RE: Final = re.compile(r"@[a-z0-9_]{4,}|\+?\d[\d\s\-()]{9,}", re.IGNORECASE)
_CAPS_RE: Final = re.compile(r"[А-ЯA-Z]")
_LETTERS_RE: Final = re.compile(r"[А-Яа-яA-Za-z]")

_SPAM_MARKERS: Final[tuple[str, ...]] = (
    "в личку", "в лс", "дёшево", "дешево", "заработок", "инвестиции",
    "приватный канал", "гарантирую доход", "промокод", "скидк", "недорого",
    "telegram", "whatsapp", "подпишись", "пиши мне", "напишите мне",
    "обучение за", "курс за", "результат за", "без вложений",
)
_TOXIC_MARKERS: Final[tuple[str, ...]] = (
    "позор", "идиот", "тупой", "бред", "ничтожес", "дурак", "ненавижу",
    "автор не понимает", "не понимает, о чём пишет", "отстой", "убожество",
)
_SUBSTANTIVE_MARKERS: Final[tuple[str, ...]] = (
    "потому что", "например", "в статье", "на практике", "формула", "источник",
    "не согласен, потому", "добавлю", "уточню", "если ", "когда ",
)

SPAM_THRESHOLD: Final = 0.7
TOXICITY_THRESHOLD: Final = 0.6
_SHORT_COMMENT_CHARS: Final = 40
_SUBSTANTIVE_HITS_FOR_CREDIT: Final = 2


@dataclass(frozen=True, slots=True)
class ModerationVerdict:
    """Оценка комментария и человекочитаемое пояснение."""

    spam_score: float
    toxicity_score: float
    verdict: str
    flag_label: str

    @property
    def is_spam(self) -> bool:
        """Комментарий следует отклонить как рекламу."""
        return self.spam_score >= SPAM_THRESHOLD

    @property
    def is_toxic(self) -> bool:
        """Комментарий оскорбителен и требует внимания модератора."""
        return self.toxicity_score >= TOXICITY_THRESHOLD


def _caps_ratio(text: str) -> float:
    """Доля заглавных букв — признак крика и спама."""
    letters = _LETTERS_RE.findall(text)
    if len(letters) < _SHORT_COMMENT_CHARS:
        return 0.0
    return len(_CAPS_RE.findall(text)) / len(letters)


def _count_markers(text: str, markers: tuple[str, ...]) -> int:
    """Сколько маркеров из набора встретилось в тексте."""
    lowered = text.lower()
    return sum(1 for marker in markers if marker in lowered)


def score_spam(text: str) -> float:
    """Вероятность того, что это реклама."""
    score = 0.0
    score += min(0.45, 0.3 * len(_URL_RE.findall(text)))
    score += min(0.3, 0.3 * len(_CONTACT_RE.findall(text)))
    # Два независимых рекламных маркера уже дают уверенный вердикт.
    score += min(0.8, 0.35 * _count_markers(text, _SPAM_MARKERS))
    score += 0.2 * _caps_ratio(text)
    if len(text.strip()) < _SHORT_COMMENT_CHARS and score > 0:
        score += 0.15
    return round(min(1.0, score), 2)


def score_toxicity(text: str) -> float:
    """Вероятность оскорбления без аргументов."""
    hits = _count_markers(text, _TOXIC_MARKERS)
    if hits == 0:
        return 0.0
    score = min(0.85, 0.35 * hits)
    # Аргументированная критика — не токсичность.
    if _count_markers(text, _SUBSTANTIVE_MARKERS) >= _SUBSTANTIVE_HITS_FOR_CREDIT:
        score *= 0.5
    return round(min(1.0, score), 2)


def review(text: str) -> ModerationVerdict:
    """Полная оценка комментария для очереди премодерации."""
    spam = score_spam(text)
    toxicity = score_toxicity(text)

    if spam >= SPAM_THRESHOLD:
        return ModerationVerdict(
            spam,
            toxicity,
            "реклама, рекомендую отклонить",
            f"спам {spam:.0%}",
        )
    if toxicity >= TOXICITY_THRESHOLD:
        return ModerationVerdict(
            spam,
            toxicity,
            "оскорбление без аргументов",
            f"токсичность {toxicity:.0%}",
        )
    if _count_markers(text, _SUBSTANTIVE_MARKERS) >= _SUBSTANTIVE_HITS_FOR_CREDIT:
        return ModerationVerdict(spam, toxicity, "содержательно", "на проверке")
    return ModerationVerdict(spam, toxicity, "по теме, спама нет", "на проверке")


# Причины отказа, когда решение принято без гардрейла — по эвристикам.
_SPAM_REASON: Final = "похоже на рекламу"
_TOXIC_REASON: Final = "оскорбления в адрес участников"

# Пометка для очереди: сюда попадают только комментарии, которые автопроверку
# не прошли по технической причине. Всё проверенное публикуется сразу.
UNCHECKED_NOTE: Final = "автопроверка недоступна, нужен глаз модератора"


@dataclass(frozen=True, slots=True)
class Screening:
    """Итог проверки комментария на входе."""

    allowed: bool
    reason: str
    verdict: ModerationVerdict
    # False означает, что вердикта модели нет: она выключена или не ответила.
    checked: bool

    @property
    def note(self) -> str:
        """Подсказка модератору, которая ляжет в очередь премодерации."""
        return self.verdict.verdict if self.checked else UNCHECKED_NOTE


async def screen(
    text: str,
    images: Sequence[str] = (),
    guard: ContentGuard | None = None,
) -> Screening:
    """Пропускать ли комментарий и что показать читателю, если нет.

    Вердикт модели окончателен: проверенный комментарий публикуется сразу,
    нарушение отклоняется с причиной. Ручного шага между ними нет — ради
    этого модерация и делалась автоматической.

    Недоступный гардрейл — единственный случай, когда решение принимают
    эвристики. Они настроены строго: подозрительное отклоняется с
    объяснением, а остальное уходит в очередь и ждёт человека, потому что
    публиковать непроверенное нельзя.
    """
    verdict = review(text)
    decision = await (guard or ContentGuard()).inspect(text, images)

    if decision.blocked:
        return Screening(allowed=False, reason=decision.reason, verdict=verdict, checked=True)
    if decision.checked:
        return Screening(allowed=True, reason="", verdict=verdict, checked=True)

    log.warning("moderation_unavailable_falling_back", spam=verdict.spam_score)
    if verdict.is_spam:
        return Screening(allowed=False, reason=_SPAM_REASON, verdict=verdict, checked=False)
    if verdict.is_toxic:
        return Screening(allowed=False, reason=_TOXIC_REASON, verdict=verdict, checked=False)
    return Screening(allowed=True, reason="", verdict=verdict, checked=False)
