"""Источник-образец и проверяющий, у которого он единственный."""

from datetime import date

from app.features.news.claims import Verifier

SOURCE = (
    "Anthropic released Claude Opus 5 on 14 September 2026. The model supports "
    "a 2 million token context window and costs $5 per million input tokens. "
    "«This changes the economics of inference», said Dario Amodei. It scores "
    "82.1 percent on SWE-bench Verified."
)


def _verifier() -> Verifier:
    """Проверяющий с одним источником."""
    return Verifier({"e1": SOURCE}, event_at=date(2026, 9, 14))
