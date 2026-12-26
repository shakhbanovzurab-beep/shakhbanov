"""Гардрейл-заглушка: тесты не ходят к провайдеру за вердиктом.

Каждый тест, который создаёт комментарий, обязан сказать, в каком состоянии
находится модерация: пропускает, запрещает или недоступна. Без этого легко
написать проверку, которая молча опирается на «модерации нет вовсе», — а
именно так выглядит окружение без ключа OpenRouter.
"""

from collections.abc import Sequence

from app.shared.moderation import ContentGuard, GuardVerdict

ALLOWS = GuardVerdict(allowed=True)
UNAVAILABLE = GuardVerdict(allowed=True, checked=False)
BLOCKS = GuardVerdict(
    allowed=False,
    categories=("Profanity",),
    reason="нецензурная лексика",
)


class StubGuard(ContentGuard):
    """Гардрейл с заготовленным ответом; запоминает, что ему показали."""

    def __init__(self, verdict: GuardVerdict) -> None:
        self._verdict = verdict
        self.seen_text: str = ""
        self.seen_images: list[str] = []
        self.calls = 0

    async def inspect(self, text: str, images: Sequence[str] = ()) -> GuardVerdict:
        """Возвращает заготовленный вердикт, не выходя в сеть."""
        self.calls += 1
        self.seen_text = text
        self.seen_images = list(images)
        return self._verdict
