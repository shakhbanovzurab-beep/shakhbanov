"""Оценка качества: доля проверенного, пересказ, читаемость и итоговый вердикт."""

from app.core.config import settings
from app.features.news.claims import Checked, Verdict
from app.features.news.quality import assess, longest_verbatim, readability
from app.shared.enums import NewsClaimKind, NewsClaimStatus
from tests.news_claims.sample_source import SOURCE


def test_the_share_counts_only_what_could_be_checked() -> None:
    """Доля должна мерить работу проверки, а не долю суждений в тексте."""
    verdict = Verdict(
        [
            Checked(NewsClaimKind.NUMBER, "a", {}, NewsClaimStatus.SUPPORTED, "e1"),
            Checked(NewsClaimKind.NUMBER, "b", {}, NewsClaimStatus.UNSUPPORTED, None),
            Checked(NewsClaimKind.CAUSAL, "c", {}, NewsClaimStatus.UNCHECKABLE, None),
        ],
    )
    assert verdict.total == 2
    assert verdict.share == 0.5
    assert len(verdict.unsupported) == 1


def test_a_retelling_shows_up_as_a_number() -> None:
    """Запрещён не повтор факта, а пересказ подряд — и меряется он.

    Замер на живой статье: текст, написанный своими словами, дал 16 слов
    подряд — цену, названия продуктов и цитату, которые правила требуют
    переносить дословно, — а переписанный источник 51. Прежняя мера, доля
    общих кусков из пяти слов, наказывала ровно за точность.
    """
    own = (
        "Компания Anthropic представила новую модель. По заявлению разработчика, "
        "она работает с очень большим объёмом текста и стоит дешевле прежней."
    )
    assert longest_verbatim(SOURCE, [SOURCE]) > settings.news_max_verbatim_words
    assert longest_verbatim(own, [SOURCE]) <= settings.news_max_verbatim_words


def test_a_quote_is_not_counted_as_copying() -> None:
    """Цитата обязана совпадать дословно, и считать её списыванием нельзя."""
    quoted = (
        'Глава компании сказал: "This changes the economics of inference for '
        'long-running agents", и это единственная прямая речь в заметке.'
    )
    assert longest_verbatim(quoted, [SOURCE]) <= settings.news_max_verbatim_words


def test_a_wall_of_text_reads_worse_than_a_structured_note() -> None:
    wall = " ".join(["Это очень длинное предложение про модель и её возможности."] * 12)
    good = (
        "**Кратко**\n\n- Модель вышла.\n- Цена названа.\n\n"
        "## Что произошло\n\nAnthropic выпустила модель. Она доступна в API.\n\n"
        "## Почему это важно\n\nЦена ниже прежней. Контекст больше.\n"
    )
    assert readability(good) > readability(wall)


def test_conflicting_claims_are_a_fatal_flaw() -> None:
    """Текст, спорящий с источником, не чинится доработкой."""
    verdict = Verdict(
        [
            Checked(NewsClaimKind.NUMBER, "a", {}, NewsClaimStatus.SUPPORTED, "e1"),
            Checked(NewsClaimKind.NUMBER, "b", {}, NewsClaimStatus.CONFLICTING, "e1"),
        ],
    )
    quality = assess("## Раздел\n\nТекст.", verdict, [SOURCE])
    assert quality.fatal == "conflicting_claims"
    assert quality.verdict == "fail"


def test_a_clean_draft_passes() -> None:
    verdict = Verdict(
        [
            Checked(NewsClaimKind.NUMBER, str(index), {}, NewsClaimStatus.SUPPORTED, "e1")
            for index in range(10)
        ],
    )
    body = (
        "**Кратко**\n\n- Факт.\n\n## Что произошло\n\nКороткий абзац.\n\n"
        "## Что известно\n\nЕщё один короткий абзац.\n"
    )
    assert assess(body, verdict, [SOURCE]).verdict == "pass"


def test_a_draft_with_gaps_goes_back_for_revision() -> None:
    checked = [
        Checked(NewsClaimKind.NUMBER, str(index), {}, NewsClaimStatus.SUPPORTED, "e1")
        for index in range(17)
    ]
    checked += [
        Checked(NewsClaimKind.NUMBER, "x", {}, NewsClaimStatus.UNSUPPORTED, None),
        Checked(NewsClaimKind.NUMBER, "y", {}, NewsClaimStatus.UNSUPPORTED, None),
        Checked(NewsClaimKind.NUMBER, "z", {}, NewsClaimStatus.UNSUPPORTED, None),
    ]
    body = "## Раздел\n\nТекст.\n\n## Другой\n\nТекст.\n"
    assert assess(body, Verdict(checked), [SOURCE]).verdict == "revise"
