"""Сверка утверждений: числа после нормализации и прямая речь с говорящим."""

from app.features.news.claim_text import normalize
from app.shared.enums import NewsClaimKind, NewsClaimStatus
from tests.news_claims.sample_source import _verifier


def test_a_decimal_number_survives_normalisation() -> None:
    """Точка между цифрами — часть числа, а не пунктуация.

    Без этой оговорки «82.1» превращалось в «82 1», и результат на бенчмарке
    не подтверждался ни разу: в источнике он есть, а искали мы другое число.
    """
    assert "82.1" in normalize("It scores 82.1% on SWE-bench.")
    checked = _verifier().check(
        NewsClaimKind.NUMBER,
        "82.1 percent on SWE-bench",
        {"value": "82.1", "unit": "percent"},
    )
    assert checked.status is NewsClaimStatus.SUPPORTED


def test_a_number_mislabelled_as_a_name_is_still_checked() -> None:
    """Ошибка в разметке рода не должна становиться обходом проверки.

    Замер на живом прогоне: проверяющий назвал «entity» целое предложение с
    ценой и объёмом контекста, а языковая поблажка такое утверждение прощала.
    Так выдуманное число уходило бы в статью под видом пересказа.
    """
    checker = _verifier()
    true_claim = checker.check(
        NewsClaimKind.ENTITY,
        "Модель поддерживает контекстное окно в 2 миллиона токенов",
        {},
    )
    invented = checker.check(
        NewsClaimKind.ENTITY,
        "Модель поддерживает контекстное окно в 9 миллионов токенов",
        {},
    )
    assert true_claim.status is NewsClaimStatus.SUPPORTED
    assert invented.status is NewsClaimStatus.UNSUPPORTED
    assert invented.note == "число не найдено"


def test_a_date_keeps_its_own_check() -> None:
    """У даты своя строгая проверка, и числовая её не подменяет."""
    checked = _verifier().check(NewsClaimKind.DATE, "14 сентября", {"date": "2026-09-14"})
    assert checked.status is NewsClaimStatus.SUPPORTED
    assert checked.kind is NewsClaimKind.DATE


def test_attribution_needs_the_speaker_next_to_what_was_said() -> None:
    """Мало найти имя — надо найти его рядом со сказанным.

    Живой пример, ради которого проверка усилена: источник сообщал от лица
    компании, что модель обучена на тех же данных, а заметка приписала это
    Амодеи, чья цитата была про экономику вывода. Имя есть, утверждение есть,
    связи между ними нет.
    """
    checker = _verifier()
    right = checker.check(
        NewsClaimKind.ATTRIBUTION,
        "Амодеи сказал про economics of inference",
        {"speaker": "Dario Amodei"},
    )
    wrong = checker.check(
        NewsClaimKind.ATTRIBUTION,
        "Амодеи сообщил, что enterprise pricing has not been announced",
        {"speaker": "Dario Amodei"},
    )
    assert right.status is NewsClaimStatus.SUPPORTED
    assert wrong.status is NewsClaimStatus.UNSUPPORTED


def test_the_speaker_is_found_whatever_the_model_calls_the_field() -> None:
    """Ключ, под которым модель кладёт имя, меняется от вызова к вызову.

    Перебирать известные имена ключей бессмысленно — их список никогда не
    будет полным. На живом прогоне проверяющий положил имя под «person», и
    верная атрибуция оказалась неподтверждённой.
    """
    checker = _verifier()
    for key in ("speaker", "source", "person", "author"):
        checked = checker.check(
            NewsClaimKind.ATTRIBUTION,
            "сказал про economics of inference",
            {key: "Dario Amodei"},
        )
        assert checked.status is NewsClaimStatus.SUPPORTED, key


def test_a_framing_phrase_is_not_a_claim() -> None:
    """«По сообщению компании» ничего не утверждает — оно обрамляет.

    Требовать совпадения таких оборотов значит требовать совпадения
    формулировок, а не фактов.
    """
    checked = _verifier().check(
        NewsClaimKind.ATTRIBUTION,
        "according to Anthropic's announcement",
        {"source": "Anthropic"},
    )
    assert checked.status is NewsClaimStatus.SUPPORTED


def test_an_unknown_speaker_is_not_attributed() -> None:
    checked = _verifier().check(
        NewsClaimKind.ATTRIBUTION,
        "По словам Сэма Альтмана, модель дешевле",
        {"speaker": "Sam Altman"},
    )
    assert checked.status is NewsClaimStatus.UNSUPPORTED


def test_a_digit_in_a_product_name_is_not_a_quantity() -> None:
    """«Claude Opus 5», «GPT-6», «o5» — цифра здесь часть имени.

    Первая редакция выдумывала единицу из последнего слова фразы, и верное
    утверждение «по умолчанию у Claude Opus 5 нет доступа к интернету»
    оказывалось неподтверждённым: «единицей» становилось слово «интернету».
    """
    checked = _verifier().check(
        NewsClaimKind.ENTITY,
        "По умолчанию у Claude Opus 5 нет доступа к интернету",
        {},
    )
    assert checked.status is NewsClaimStatus.SUPPORTED


def test_an_invented_quantity_still_fails_without_a_known_unit() -> None:
    """Снятие требования к единице не должно пропускать выдуманное число."""
    checked = _verifier().check(
        NewsClaimKind.ENTITY,
        "Модель обучалась на 4096 машинах",
        {},
    )
    assert checked.status is NewsClaimStatus.UNSUPPORTED
