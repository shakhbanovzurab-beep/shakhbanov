"""Сверка утверждений: русская статья против английского источника."""

from app.features.news.claims import Checked, Verdict
from app.features.news.quality import assess
from app.shared.enums import NewsClaimKind, NewsClaimStatus
from tests.news_claims.sample_source import SOURCE, _verifier


def test_a_number_in_russian_matches_an_english_source() -> None:
    """Статья пишется по-русски, источник почти всегда английский.

    «5 долларов за миллион входных токенов» и «$5 per million input tokens» —
    одно утверждение. Без таблицы единиц оно не подтверждалось ни разу: на
    живом прогоне так провалились все числа русской версии.
    """
    checker = _verifier()
    price = checker.check(
        NewsClaimKind.NUMBER,
        "Стоимость составляет 5 долларов за миллион входных токенов",
        {"value": "5", "unit": "долларов"},
    )
    context = checker.check(
        NewsClaimKind.NUMBER,
        "Контекстное окно — 2 миллиона токенов",
        {"value": "2 миллиона", "unit": "токенов"},
    )
    assert price.status is NewsClaimStatus.SUPPORTED
    assert context.status is NewsClaimStatus.SUPPORTED


def test_a_wrong_unit_still_fails_across_languages() -> None:
    """Смысл единицы сверяется, а не написание — но сверяется."""
    wrong = _verifier().check(
        NewsClaimKind.NUMBER,
        "Мощность 5 мегаватт",
        {"value": "5", "unit": "мегаватт"},
    )
    assert wrong.status is NewsClaimStatus.UNSUPPORTED


def test_a_quote_wrapped_in_attribution_is_still_found() -> None:
    """Модель приносит цитату вместе со словами автора.

    Сверять надо ровно то, что в кавычках: без этого проверка искала в
    источнике фразу вместе с «сказал такой-то» и не находила ничего.
    """
    found = _verifier().check(
        NewsClaimKind.QUOTE,
        "Дарио Амодеи заявил: «This changes the economics of inference»",
        {},
    )
    assert found.status is NewsClaimStatus.SUPPORTED


def test_a_translated_quote_is_not_excused() -> None:
    """Выдуманная цитата — худшая из подделок, и лазейки ей не положено.

    Языковая граница прощает пересказанное предложение, но не цитату: кто
    хочет говорить по-русски, излагает косвенной речью, без кавычек.
    """
    translated_quote = _verifier().check(
        NewsClaimKind.QUOTE,
        "Амодеи сказал: «это меняет экономику вывода»",
        {},
    )
    assert translated_quote.status is NewsClaimStatus.UNSUPPORTED


def test_a_translated_statement_is_unverifiable_not_unsupported() -> None:
    """Разница принципиальная: неподтверждённое удаляется.

    Без неё машина вырезала бы из собственных верных статей всё, кроме цифр.
    """
    retold = _verifier().check(
        NewsClaimKind.ENTITY,
        "Выпуск состоялся в понедельник",
        {},
    )
    assert retold.status is NewsClaimStatus.UNCHECKABLE
    assert retold.note == "перевод источника"


def test_a_name_survives_translation_and_is_checked_normally() -> None:
    """Имя собственное перевод переживает, и спрос с него обычный."""
    checker = _verifier()
    real = checker.check(NewsClaimKind.ENTITY, "Компания Anthropic", {"name": "Anthropic"})
    fake = checker.check(NewsClaimKind.ENTITY, "Компания Vercel", {"name": "Vercel"})
    assert real.status is NewsClaimStatus.SUPPORTED
    assert fake.status is NewsClaimStatus.UNSUPPORTED


def test_a_text_of_general_words_does_not_pass() -> None:
    """Формально к нему не придраться — придираться не к чему.

    Ловится это требованием к числу подтверждённых фактов, а не долей
    непроверяемого: у текста из общих слов подтверждать нечего.
    """
    checked = Verdict(
        [Checked(NewsClaimKind.NUMBER, "a", {}, NewsClaimStatus.SUPPORTED, "e1")]
        + [
            Checked(NewsClaimKind.ENTITY, str(index), {}, NewsClaimStatus.UNCHECKABLE, None)
            for index in range(5)
        ],
    )
    quality = assess("## Раздел\n\nТекст.\n\n## Другой\n\nТекст.", checked, [SOURCE])
    assert quality.fatal == "too_few_facts"
    assert quality.verdict == "fail"


def test_a_translated_article_with_real_facts_passes() -> None:
    """Через языковую границу непроверяемых предложений всегда большинство.

    Замер на живом прогоне: три подтверждённых факта при шести
    непроверяемых — 67%, — и это нормальная статья. Первая редакция порога
    стояла на половине и отвергала именно такие.
    """
    checked = Verdict(
        [
            Checked(NewsClaimKind.NUMBER, str(index), {}, NewsClaimStatus.SUPPORTED, "e1")
            for index in range(3)
        ]
        + [
            Checked(NewsClaimKind.ENTITY, str(index), {}, NewsClaimStatus.UNCHECKABLE, None)
            for index in range(6)
        ],
    )
    quality = assess("## Раздел\n\nТекст.\n\n## Другой\n\nТекст.", checked, [SOURCE])
    assert quality.supported == 3
    assert quality.fatal is None
    assert quality.verdict == "pass"
