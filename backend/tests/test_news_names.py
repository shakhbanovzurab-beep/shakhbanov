"""Имена событий: слово с большой буквы — ещё не имя.

Замер 13 октября: препринт Apple «Self-Compacting Language Model Agents» и
чужой препринт arXiv «EvoBelief» склеились в одно событие по единственному
общему «имени» — «Such» из начала фразы в обоих лидах. Две разные работы
засчитались как два независимых подтверждения, и машина выпустила новость о
событии, которого не было.
"""

from app.features.news.filters import entities, identifying

APPLE = (
    "Self-Compacting Language Model Agents Long agent traces composed of chains "
    "of thought and tool calls accumulate stale content that anchor subsequent "
    "generations. Existing scaffolds mitigate it with fixed-interval compaction "
    "triggered at a token threshold. Such triggers pay no heed to trajectory "
    "structure. We propose SELFCOMPACT,"
)

EVOBELIEF = (
    "EvoBelief: Falsifiable World Models for Self-Improving LLM Agents "
    "arXiv:2610.12789v1 Announce Type: new Abstract: Self-evolving LLM agents "
    "typically improve how they act through accumulated experience. Yet even "
    "procedurally capable agents can fail when their beliefs are outdated. Such "
    "beliefs can shift."
)


def test_two_different_papers_share_no_name() -> None:
    """Общих имён нет — значит, и склеивать по именам нечего."""
    assert identifying(APPLE) & identifying(EVOBELIEF) == set()


def test_the_real_names_survive() -> None:
    """Отсев не задевает то, что действительно называет работу."""
    assert "selfcompact" in entities(APPLE)
    assert "evobelief" in entities(EVOBELIEF)


def test_sentence_starters_and_arxiv_boilerplate_are_not_names() -> None:
    found = entities(EVOBELIEF) | entities(APPLE)
    assert not found & {"such", "yet", "existing", "long", "announce", "type", "abstract"}


def test_a_descriptive_compound_is_not_a_name() -> None:
    """«Self-improving» описывает предмет, а не называет его."""
    assert not {name for name in entities(EVOBELIEF) if name.startswith("self-")}


def test_a_company_at_the_start_of_a_sentence_is_still_a_name() -> None:
    """Новость часто начинается с имени, и терять его нельзя."""
    assert "microsoft" in entities("Microsoft said it will rely on its own chips.")
