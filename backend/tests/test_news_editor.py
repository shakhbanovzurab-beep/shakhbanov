"""Граф письма: маршруты, потолок доработок и граница безопасности."""

import json
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import settings
from app.features.news.editor import Editor
from app.features.news.models import NewsEvent, NewsEvidence
from app.features.news.package import Extract, Fact, Number, Package, Source
from app.features.news.source_models import NewsSource
from app.shared.enums import Locale, NewsClaimStatus, NewsEventKind, SourceKind

SOURCE_TEXT = (
    "Anthropic released Claude Opus 5 on 15 September 2026. The model supports a "
    "2 million token context window and costs 5 dollars per million input tokens."
)

#: Тело заметки написано своими словами нарочно: дословный перенос
#: предложений источника поднимает совпадение выше предела, и черновик
#: справедливо отвергается — проверено.
BODY = (
    "**Кратко**\n\n"
    "- Вышла новая модель компании.\n"
    "- Объём окна — 2 million tokens.\n\n"
    "## Что произошло\n\n"
    "Компания представила очередное поколение своей системы 15 September 2026, "
    "открыв к ней доступ через программный интерфейс.\n\n"
    "## Что известно\n\n"
    "За обработку миллиона входных единиц разработчик просит 5 dollars, "
    "что заметно ниже прежнего уровня.\n"
)


@pytest.fixture(autouse=True)
def _key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ключ провайдера: без него клиент отказывает до всякого запроса."""
    monkeypatch.setattr(settings, "openrouter_api_key", SecretStr("test-key"))


def _package() -> Package:
    """Пакет с одним источником."""
    event = NewsEvent(title="Anthropic releases Claude Opus 5", topic="llm")
    event.kind = NewsEventKind.LAUNCH
    event.independent_orgs = 1
    event.has_official = True
    return Package(
        event=event,
        sources=[
            Source(
                number=1,
                evidence_id="e1",
                org="Anthropic",
                tier=1,
                url="https://anthropic.com/news/x",
                title="Claude Opus 5",
                text=SOURCE_TEXT,
            ),
        ],
        extract=Extract(
            facts=[Fact(text="Model released", evidence=[1])],
            numbers=[Number(value="2 million", unit="tokens", subject="context", evidence=[1])],
        ),
        related=[],
    )


def _article(body: str = BODY) -> dict[str, Any]:
    """Ответ автора."""
    return {
        "title": "Anthropic выпустила Claude Opus 5",
        "lead": "Модель доступна в API.",
        "key_facts": ["Контекст 2 миллиона токенов"],
        "body_md": body,
        "used_evidence": [1],
    }


def _claims(*items: tuple[str, str, dict[str, str]]) -> dict[str, Any]:
    """Ответ проверяющего."""
    return {
        "claims": [
            {"kind": kind, "text": text, "normalized": normalized}
            for kind, text, normalized in items
        ],
    }


#: Подтверждаемое утверждение: значение и единица есть в источнике.
_GOOD = ("number", "2 million tokens", {"value": "2 million", "unit": "token"})


def _mostly_good(bad: int, good: int = 9) -> dict[str, Any]:
    """Разбор с заданным числом подтверждаемых и выдуманных утверждений.

    Числа не произвольные: доработка начинается ниже 0.92 и кончается на
    0.80, и чтобы проверить именно её, доля обязана лечь между ними. А
    подтверждённых должно быть не меньше трёх — статья обязана на чём-то
    стоять.
    """
    items = [_GOOD] * good
    items += [
        (
            "number",
            f"{80 + index} процентов на SWE-bench",
            {"value": str(80 + index), "unit": "percent"},
        )
        for index in range(bad)
    ]
    return _claims(*items)


_META = {
    "seo_title": "Anthropic выпустила Claude Opus 5",
    "seo_description": "Модель доступна в API с 15 сентября 2026 года.",
    "slug": "anthropic-claude-opus-5",
    "keywords": ["anthropic"],
}


class _Models(httpx.AsyncBaseTransport):
    """Модели понарошку: отвечают по очереди и запоминают вопросы."""

    def __init__(self, *answers: dict[str, Any]) -> None:
        self._answers = list(answers)
        self.asked: list[dict[str, Any]] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        self.asked.append(payload)
        answer = self._answers.pop(0) if self._answers else {}
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(answer, ensure_ascii=False)}}]},
        )

    @property
    def models(self) -> list[str]:
        """Какие модели спрашивали, по порядку."""
        return [item["model"] for item in self.asked]


async def test_a_clean_draft_goes_straight_to_metadata() -> None:
    """Путь без доработки: написать, разобрать, сверить, оформить."""
    supported = _claims(
        ("number", "2 million tokens", {"value": "2 million", "unit": "token"}),
        ("number", "5 dollars", {"value": "5", "unit": "dollar"}),
        ("date", "15 September 2026", {"date": "2026-09-15"}),
    )
    models = _Models(_article(), supported, _META)
    async with httpx.AsyncClient(transport=models) as client:
        written = await Editor(_package(), client).write(Locale.RU)

    assert written.ok
    assert written.rounds == 0
    assert written.meta is not None
    assert written.quality is not None
    assert written.quality.verdict == "pass"


async def test_the_author_and_the_checker_are_different_models() -> None:
    """Та, что сочинила факт, охотно его и подтвердит.

    Поэтому автор и проверяющий — сознательно разные модели.
    """
    models = _Models(_article(), _claims(), _META)
    async with httpx.AsyncClient(transport=models) as client:
        await Editor(_package(), client).write(Locale.RU)

    assert models.models[0] == settings.news_author_model
    assert models.models[1] == settings.news_checker_model
    assert models.models[0] != models.models[1]


async def test_unsupported_claims_send_the_draft_back() -> None:
    """Неподтверждённое удаляется, а не смягчается."""
    invented = _mostly_good(bad=1)
    clean = _mostly_good(bad=0, good=4)
    models = _Models(_article(), invented, _article(), clean, _META)

    async with httpx.AsyncClient(transport=models) as client:
        written = await Editor(_package(), client).write(Locale.RU)

    assert written.rounds == 1
    assert written.ok
    assert written.quality is not None
    assert written.quality.verdict == "pass"


async def test_the_revision_prompt_names_what_did_not_hold() -> None:
    """Доработка наугад — не доработка."""
    invented = _mostly_good(bad=1)
    clean = _mostly_good(bad=0, good=4)
    models = _Models(_article(), invented, _article(), clean, _META)

    async with httpx.AsyncClient(transport=models) as client:
        await Editor(_package(), client).write(Locale.RU)

    revise = models.asked[2]["messages"][1]["content"]
    assert "80 процентов на SWE-bench" in revise
    assert "не подтвердилось" in revise


async def test_revision_stops_at_the_ceiling() -> None:
    """Модель, не справившаяся дважды, не справится и на третий."""
    bad = _mostly_good(bad=1)
    models = _Models(_article(), bad, _article(), bad, _article(), bad, _article(), bad)

    async with httpx.AsyncClient(transport=models) as client:
        written = await Editor(_package(), client).write(Locale.RU)

    assert written.rounds == settings.news_revise_rounds
    assert written.quality is not None
    assert written.quality.verdict != "pass"


async def test_a_refusing_author_stops_the_graph() -> None:
    """Разбирать нечего: дальше идти незачем."""
    models = _Models({"нет": "схемы"}, {"нет": "схемы"})
    async with httpx.AsyncClient(transport=models) as client:
        written = await Editor(_package(), client).write(Locale.RU)

    assert not written.ok
    assert written.failure == "author_refused"
    assert len(models.asked) == 2, "две попытки автора и ни одной проверяющего"


async def test_the_package_reaches_the_author_only_as_data() -> None:
    """Пакет собран из чужих текстов и едет огороженным."""
    models = _Models(_article(), _claims(), _META)
    async with httpx.AsyncClient(transport=models) as client:
        await Editor(_package(), client).write(Locale.RU)

    system, user = models.asked[0]["messages"]
    assert system["role"] == "system"
    assert "Claude Opus 5" not in system["content"], "материал не в правилах"
    assert "DATA-" in user["content"], "материал огорожен"


async def test_the_english_version_gets_english_rules() -> None:
    """Английская версия пишется, а не переводится."""
    models = _Models(_article(), _claims(), _META)
    async with httpx.AsyncClient(transport=models) as client:
        await Editor(_package(), client).write(Locale.EN)

    rules = models.asked[0]["messages"][0]["content"]
    assert "Write in English" in rules
    assert "never a transliteration" in rules


async def test_causal_claims_do_not_spoil_the_share() -> None:
    """Доля должна мерить работу проверки, а не долю суждений в тексте."""
    mixed = _claims(
        _GOOD,
        ("number", "5 dollars", {"value": "5", "unit": "dollar"}),
        ("date", "15 September 2026", {"date": "2026-09-15"}),
        ("causal", "это обрушит цены", {}),
        ("causal", "и заставит конкурентов ответить", {}),
    )
    models = _Models(_article(), mixed, _META)
    async with httpx.AsyncClient(transport=models) as client:
        written = await Editor(_package(), client).write(Locale.RU)

    assert written.quality is not None
    assert written.quality.supported_share == 1.0
    assert written.quality.claims_total == 3, "суждения в знаменатель не идут"
    assert sum(1 for item in written.checked if item.status is NewsClaimStatus.UNCHECKABLE) == 2


def test_evidence_ids_map_back_to_sources() -> None:
    """Автор ссылается номерами, а сверка — идентификаторами."""
    package = _package()
    assert package.evidence_of([1]) == ["e1"]
    assert package.evidence_of([7]) == []


def test_a_package_without_facts_is_empty() -> None:
    """Писать не из чего — значит не писать."""
    package = _package()
    bare = Package(
        event=package.event,
        sources=package.sources,
        extract=Extract(),
        related=[],
    )
    assert bare.empty
    assert not package.empty


def test_the_prompt_package_never_carries_urls() -> None:
    """Поход по ссылке из текста — путь, которым чужая страница диктует.

    Автору достаётся прочитанный и сохранённый материал, а не адрес, по
    которому можно сходить.
    """
    shown = json.dumps(_package().as_prompt(), ensure_ascii=False)
    assert "http" not in shown


def test_unused_imports_stay_honest() -> None:
    """Санити-проверка набора: модели слайса импортируются без циклов."""
    assert NewsEvidence.__tablename__ == "news_evidence"
    assert NewsSource.__tablename__ == "news_sources"
    assert SourceKind.OFFICIAL.value == "official"
