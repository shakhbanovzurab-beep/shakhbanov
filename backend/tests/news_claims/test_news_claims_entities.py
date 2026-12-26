"""Сверка утверждений: что называет утверждение и чем это подтверждается."""

from datetime import date

from app.features.news.claim_text import amount
from app.features.news.claim_values import asserted
from app.features.news.claims import Verifier
from app.shared.enums import NewsClaimKind, NewsClaimStatus


def test_an_entity_claim_is_checked_by_what_it_names() -> None:
    """Ключи разбора произвольны, и проверка не вправе от них зависеть.

    Прежняя проверка спрашивала ключ `name` и, не найдя, искала в источнике
    предложение целиком. На живом прогоне `name` не встретился ни разу:
    проверяющий называл поле то `software`, то `hardware`, то `integrations`.
    Пересказ своими словами не совпадает с источником никогда — и утверждение
    оказывалось неподтверждённым независимо от того, правда ли оно.
    """
    source = (
        "Perplexity Portable Computer is now available on Windows. Built-in tools "
        "include a proprietary sandbox called SPACE. Connectors for Microsoft "
        "Outlook, OneDrive and GitHub extend its reach."
    )
    verifier = Verifier({"nvidia": source})

    named = verifier.check(
        NewsClaimKind.ENTITY,
        "Perplexity has released Portable Computer on Windows.",
        {"developer": "Perplexity", "software": "Portable Computer", "platform": "Windows"},
    )
    assert named.status is NewsClaimStatus.SUPPORTED, "названное в источнике есть"

    listed = verifier.check(
        NewsClaimKind.ENTITY,
        "Connectors extend its reach.",
        {"integrations": "Microsoft Outlook, OneDrive, GitHub"},
    )
    assert listed.status is NewsClaimStatus.SUPPORTED, "перечисление проверяется по частям"


def test_an_invented_entity_is_still_unsupported() -> None:
    """Проверка по названному не должна стать поблажкой.

    Ни языковой: русское утверждение о выдуманном продукте раньше уходило в
    непроверяемые как «перевод источника». Названное перевод переживает, и
    спрос с такого утверждения обычный.
    """
    verifier = Verifier({"nvidia": "Perplexity Portable Computer is available on Windows."})

    invented = verifier.check(
        NewsClaimKind.ENTITY,
        "Mistral представила Le Chat Ultra.",
        {"company": "Mistral", "product": "Le Chat Ultra"},
    )
    assert invented.status is NewsClaimStatus.UNSUPPORTED

    partial = verifier.check(
        NewsClaimKind.ENTITY,
        "Функция работает и на macOS.",
        {"platform": "macOS"},
    )
    assert partial.status is NewsClaimStatus.UNSUPPORTED, "каждое названное обязано найтись"


def test_a_claim_that_names_nothing_falls_back_to_the_sentence() -> None:
    """Разбор без значений проверить нечем — остаётся прежний путь."""
    verifier = Verifier({"nvidia": "Perplexity Portable Computer is available on Windows."})
    empty = verifier.check(NewsClaimKind.ENTITY, "По сообщению компании, всё хорошо.", {})
    assert empty.status is NewsClaimStatus.UNCHECKABLE
    assert empty.note == "перевод источника"


def test_short_values_do_not_confirm_anything() -> None:
    """«ии», «api», «pc» есть в любом тексте про технологии."""
    assert asserted({"kind": "ИИ", "api": "API"}) == []
    assert asserted({"company": "Anthropic"}) == ["anthropic"]


def test_a_claim_that_names_a_date_is_checked_as_a_date() -> None:
    """Разбор называет дату — значит, утверждение о дате, как бы род ни назвали.

    Числовая проверка её не берёт: в «14 сентября 2026 года» она видит число
    14 с единицей «сентября», не находит такой пары в источнике и объявляет
    неподтверждённым то, что сверяется разбором даты за один шаг. На живом
    прогоне так отвалились обе даты статьи.
    """
    verifier = Verifier(
        {"e1": "Perplexity released Portable Computer on 14 September 2026."},
        event_at=date(2026, 9, 14),
    )

    checked = verifier.check(
        NewsClaimKind.NUMBER,
        "14 сентября 2026 года Perplexity выпустила Portable Computer.",
        {"date": "2026-09-14"},
    )

    assert checked.status is NewsClaimStatus.SUPPORTED
    assert checked.kind is NewsClaimKind.DATE, "род исправлен по разбору"


def test_a_value_in_another_script_is_not_demanded() -> None:
    """Требовать русское значение в английском источнике — требовать невозможного.

    «добавление Portable Computer» и «подписка Pro или Max» — это перевод, а
    не название. Названия перевод переживают и проверяются как обычно.
    """
    source = "Perplexity released Portable Computer for Windows. A Pro subscription is required."
    verifier = Verifier({"e1": source})

    mixed = verifier.check(
        NewsClaimKind.ENTITY,
        "Perplexity добавила Portable Computer в приложение для Windows.",
        {"action": "добавление Portable Computer", "platform": "Windows"},
    )
    assert mixed.status is NewsClaimStatus.SUPPORTED, "проверено по названиям"

    prose = verifier.check(
        NewsClaimKind.ENTITY,
        "Для работы требуется подписка Pro или Max.",
        {"requirement": "подписка Pro или Max"},
    )
    assert prose.status is NewsClaimStatus.UNCHECKABLE, "искать нечего, а не не нашлось"
    assert prose.note == "перевод источника"


def test_an_invented_name_survives_neither_relaxation() -> None:
    """Обе поблажки не должны пропустить выдуманное."""
    verifier = Verifier({"e1": "Perplexity released Portable Computer for Windows."})

    invented = verifier.check(
        NewsClaimKind.ENTITY,
        "Mistral выпустила Le Chat Ultra.",
        {"company": "Mistral", "product": "Le Chat Ultra"},
    )
    assert invented.status is NewsClaimStatus.UNSUPPORTED


def test_a_unit_glued_to_its_number_is_still_a_number() -> None:
    """Спецификации пишут «32GB», и это число с единицей, а не третье слово.

    Нормализация склеивала их в «32gb», где числа 32 нет вовсе. На живом
    прогоне так не подтвердились подряд все пять объёмов видеопамяти — при
    том, что в источнике они стояли теми же знаками.
    """
    source = "Requires RTX 5090 (32GB) or RTX PRO Blackwell 6000 (96GB)."
    verifier = Verifier({"e1": source})

    for value in ("32", "96"):
        checked = verifier.check(
            NewsClaimKind.NUMBER, f"({value}GB)", {"unit": "GB", "value": value}
        )
        assert checked.status is NewsClaimStatus.SUPPORTED, value

    invented = verifier.check(NewsClaimKind.NUMBER, "(128GB)", {"unit": "GB", "value": "128"})
    assert invented.status is NewsClaimStatus.UNSUPPORTED, "выдуманный объём не проходит"


def test_a_number_does_not_swallow_its_neighbour() -> None:
    """Пробел внутри числа — только между группами по три цифры.

    Прежнее выражение разрешало пробел между любыми цифрами: в «RTX 5090 32
    GB» оно видело одно число 509032, и объём не подтверждался никогда.
    Разделитель разрядов при этом обязан работать по-прежнему.
    """
    assert amount("1 000 000 токенов") == 1_000_000
    assert amount("82.1 процента") == 82.1
    assert amount("2 million tokens") == 2_000_000

    verifier = Verifier({"e1": "The RTX 5090 32 GB card"})
    checked = verifier.check(NewsClaimKind.NUMBER, "32 GB", {"unit": "GB", "value": "32"})
    assert checked.status is NewsClaimStatus.SUPPORTED, "сосед не съедает число"


def test_a_month_of_the_event_year_is_checked_without_the_year() -> None:
    """«Ожидается в октябре» в заметке 2026 года — октябрь 2026-го.

    Раньше месяц без числа считался непроверяемым; с 13 октября месяц
    сверяется, а год источник может не повторять, если это год события.
    """
    verifier = Verifier({"e1": "PCs are expected in October."}, event_at=date(2026, 9, 14))
    october = verifier.check(NewsClaimKind.DATE, "expected in October", {"date": "2026-10"})
    november = verifier.check(NewsClaimKind.DATE, "expected in November", {"date": "2026-11"})
    last_year = verifier.check(NewsClaimKind.DATE, "expected in October", {"date": "2025-10"})
    assert october.status is NewsClaimStatus.SUPPORTED
    assert november.status is NewsClaimStatus.UNSUPPORTED
    assert last_year.status is NewsClaimStatus.UNSUPPORTED


def test_march_is_not_may() -> None:
    """Основа «ма» у мая совпадала бы с «марта»."""
    verifier = Verifier({"e1": "Сделку закрыли в марте 2024 года."})
    checked = verifier.check(NewsClaimKind.DATE, "в мае 2024", {"date": "2024-05"})
    assert checked.status is NewsClaimStatus.UNSUPPORTED


def test_a_description_built_from_the_source_counts() -> None:
    """Разбор называет не только имена, но и описания.

    «Portable Computer» стоит в источнике дословно, а «local version of the
    Perplexity Computer agent» — описание, собранное проверяющим. Дословно оно
    не встретится никогда, и требовать этого значит требовать невозможного
    второй раз: сперва так отвалились русские значения при английском
    источнике, потом английские описания при английском же.
    """
    source = (
        "Perplexity has added Portable Computer to its Perplexity app for Windows. "
        "It is the local version of the Perplexity Computer agent."
    )
    verifier = Verifier({"e1": source})

    described = verifier.check(
        NewsClaimKind.ENTITY,
        "Portable Computer is the local version of the Perplexity Computer agent.",
        {"type": "local version of Perplexity Computer agent", "feature": "Portable Computer"},
    )
    assert described.status is NewsClaimStatus.SUPPORTED, "собрано из слов источника"


def test_an_invention_has_no_words_in_the_source() -> None:
    """Поблажка держится на словаре источника, и выдумка его не переживает."""
    source = "Perplexity has added Portable Computer to its Perplexity app for Windows."
    verifier = Verifier({"e1": source})

    for text, normalized in (
        ("Mistral выпустила Le Chat Ultra.", {"company": "Mistral", "product": "Le Chat Ultra"}),
        ("Работает и на macOS.", {"platform": "macOS"}),
        ("Вышло и для планшетов Android.", {"platform": "Android tablets"}),
    ):
        checked = verifier.check(NewsClaimKind.ENTITY, text, normalized)
        assert checked.status is NewsClaimStatus.UNSUPPORTED, text
