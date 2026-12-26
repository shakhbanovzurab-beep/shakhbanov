"""Граф письма: написать, разобрать, сверить, доработать.

Граф, а не самописный цикл, — так требует §3 правил проекта, и здесь это к
месту: шагов пять, между ними ветвление и петля с потолком, и вся эта логика
должна читаться как схема, а не как вложенные условия.

```text
            ┌──────────────────────────────┐
START ──► write ──► extract ──► check ──┤ доля подтверждённых?      │
            ▲                            │  ≥ 0.92 → polish ──► END │
            └──── revise ◄───────────────┤  ≥ 0.80 → revise (×2)    │
                                         │  иначе  → END с отказом  │
                                         └──────────────────────────┘
```

**Чекпоинтера здесь нет, и это решение, а не упущение.** Официальный
чекпоинтер LangGraph поднят в процессе API, а граф работает в воркере; второй
пул на другом драйвере ради нескольких прогонов в сутки — плата без отдачи.
Взамен после каждого удавшегося шага в базу ложится сам артефакт: черновик,
утверждения, вердикты. Это лучше чекпоинта по существу — доменные данные
видит человек, они переживают смену схемы графа и по ним можно объяснить
отказ, а непрозрачный снимок состояния годится только на то, чтобы
продолжить.

Дорогая модель вызывается здесь и только здесь. До этого узла доходят единицы
событий в сутки, и это единственная причина, по которой машина вообще
окупается.
"""

import json
from dataclasses import dataclass, field
from typing import Any, Final, Literal

import httpx
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from app.core.config import settings
from app.core.logging import get_logger
from app.features.news.claims import Checked, Verdict, Verifier
from app.features.news.llm import ModelRefusedError, Structured
from app.features.news.package import Package
from app.features.news.prompts import fence
from app.features.news.quality import Quality, assess
from app.features.news.summary import with_summary
from app.features.news.writing import (
    CHECKER,
    REVISE,
    SEO,
    Article,
    Claims,
    Meta,
    author_rules,
)
from app.shared.enums import Locale, NewsClaimKind, NewsClaimStatus

log = get_logger(__name__)

#: Сколько знаков просим у ответа автора. Заметка вместе с разметкой
#: укладывается в четыре тысячи токенов; запас нужен на разделы и «Коротко».
AUTHOR_TOKENS: Final = 6_000

#: Разбор на утверждения длиннее самой статьи: их бывает под сорок.
CHECKER_TOKENS: Final = 4_000

#: Конец графа как литерал. `END` из библиотеки объявлен обычной строкой, и
#: маршрутизатор с точным типом возврата её не принимает; равенство
#: проверяется здесь, чтобы смена значения в библиотеке не прошла молча.
_STOP: Final = "__end__"
if END != _STOP:  # pragma: no cover — страховка от смены значения в библиотеке
    raise RuntimeError("LangGraph переименовал конечный узел")


class Draft(TypedDict, total=False):
    """Состояние графа: всё, что накопилось к текущему узлу."""

    locale: str
    article: dict[str, Any]
    claims: list[dict[str, Any]]
    checked: list[Checked]
    quality: dict[str, Any]
    rounds: int
    failure: str | None
    meta: dict[str, Any]


@dataclass(slots=True)
class Written:
    """Итог работы графа по одной языковой версии."""

    locale: Locale
    article: Article | None = None
    meta: Meta | None = None
    quality: Quality | None = None
    checked: list[Checked] = field(default_factory=list)
    rounds: int = 0
    failure: str | None = None

    @property
    def ok(self) -> bool:
        """Есть ли что показывать человеку."""
        return self.article is not None and self.failure is None


#: Как модели называют то же самое другими словами. Список из наблюдений на
#: живых вызовах: `gemini-3.5-flash` отдаёт «quantity» вместо «number», и без
#: этой таблицы число проверялось бы как имя — то есть слабее, чем можно.
_KIND_SYNONYMS: Final[dict[str, NewsClaimKind]] = {
    "quantity": NewsClaimKind.NUMBER,
    "amount": NewsClaimKind.NUMBER,
    "measurement": NewsClaimKind.NUMBER,
    "metric": NewsClaimKind.NUMBER,
    "price": NewsClaimKind.NUMBER,
    "percentage": NewsClaimKind.NUMBER,
    "time": NewsClaimKind.DATE,
    "datetime": NewsClaimKind.DATE,
    "statement": NewsClaimKind.QUOTE,
    "citation": NewsClaimKind.QUOTE,
    "source": NewsClaimKind.ATTRIBUTION,
    "specification": NewsClaimKind.SPEC,
    "prediction": NewsClaimKind.CAUSAL,
    "consequence": NewsClaimKind.CAUSAL,
}


def _kind_of(raw: str) -> NewsClaimKind:
    """Род утверждения из ответа модели.

    Незнакомое значение не роняет разбор: утверждение, род которого мы не
    поняли, проверяется как упоминание сущности — по вхождению в источник.
    Потерять его было бы хуже, чем проверить слабее.
    """
    name = raw.strip().lower()
    try:
        return NewsClaimKind(name)
    except ValueError:
        return _KIND_SYNONYMS.get(name, NewsClaimKind.ENTITY)


class Editor:
    """Письмо и проверка одной языковой версии."""

    def __init__(self, package: Package, client: httpx.AsyncClient | None = None) -> None:
        self._package = package
        self._ask = Structured(client)
        self._graph = _build()

    @property
    def spent_usd(self) -> float:
        """Во что обошлось письмо. Считается по ответам провайдера."""
        return self._ask.spent_usd

    async def write(self, locale: Locale) -> Written:
        """Пишет и проверяет заметку на одном языке."""
        state = await self._graph.ainvoke(
            {"locale": locale.value, "rounds": 0},
            {"configurable": {"editor": self}},
        )
        return self._result(locale, state)

    @staticmethod
    def _result(locale: Locale, state: Draft) -> Written:
        """Собирает итог из последнего состояния графа."""
        raw = state.get("article")
        quality = state.get("quality")
        return Written(
            locale=locale,
            article=Article.model_validate(raw) if raw else None,
            meta=Meta.model_validate(state["meta"]) if state.get("meta") else None,
            quality=Quality.from_dict(quality) if quality else None,
            checked=list(state.get("checked") or []),
            rounds=state.get("rounds", 0),
            failure=state.get("failure"),
        )

    # --- узлы графа ------------------------------------------------------

    async def node_write(self, state: Draft) -> dict[str, Any]:
        """Пишет заметку по пакету фактов."""
        locale = Locale(state["locale"])
        try:
            article = await self._ask.ask(
                schema=Article,
                system=author_rules(locale),
                user=_package_prompt(self._package),
                model=settings.news_author_model,
                max_tokens=AUTHOR_TOKENS,
            )
        except ModelRefusedError as exc:
            log.warning("news_author_refused", error=str(exc)[:200])
            return {"failure": "author_refused"}
        return {"article": with_summary(article.model_dump(), locale)}

    async def node_extract(self, state: Draft) -> dict[str, Any]:
        """Раскладывает готовый текст на атомарные утверждения."""
        article = state.get("article")
        if not article:
            return {"failure": "author_refused"}
        try:
            claims = await self._ask.ask(
                schema=Claims,
                system=CHECKER,
                user=fence({"статья": str(article.get("body_md", ""))}),
                model=settings.news_checker_model,
                max_tokens=CHECKER_TOKENS,
            )
        except ModelRefusedError as exc:
            log.warning("news_checker_refused", error=str(exc)[:200])
            return {"failure": "checker_refused"}
        return {"claims": [item.model_dump() for item in claims.claims]}

    def node_check(self, state: Draft) -> dict[str, Any]:
        """Сверяет утверждения с источниками — кодом, без модели."""
        package = self._package
        verifier = Verifier(
            {item.evidence_id: item.text for item in package.sources},
            event_at=package.event.event_at.date() if package.event.event_at else None,
        )
        checked = [
            verifier.check(_kind_of(item["kind"]), item["text"], item.get("normalized") or {})
            for item in state.get("claims") or []
        ]
        verdict = Verdict(checked)
        quality = assess(
            str((state.get("article") or {}).get("body_md", "")),
            verdict,
            [item.text for item in package.sources],
        )
        log.info("news_claims_checked", **quality.as_dict())
        return {"checked": checked, "quality": quality.as_dict()}

    async def node_revise(self, state: Draft) -> dict[str, Any]:
        """Переписывает заметку без неподтверждённых утверждений."""
        locale = Locale(state["locale"])
        unsupported = [
            item.text
            for item in state.get("checked") or []
            if item.status is NewsClaimStatus.UNSUPPORTED
        ]
        try:
            article = await self._ask.ask(
                schema=Article,
                system=f"{author_rules(locale)}\n\n{REVISE}",
                user=_revise_prompt(state, unsupported),
                model=settings.news_author_model,
                max_tokens=AUTHOR_TOKENS,
            )
        except ModelRefusedError as exc:
            log.warning("news_revise_refused", error=str(exc)[:200])
            return {"failure": "revise_refused"}
        fixed = with_summary(article.model_dump(), locale)
        return {"article": fixed, "rounds": state.get("rounds", 0) + 1}

    async def node_polish(self, state: Draft) -> dict[str, Any]:
        """Собирает метаданные для выдачи."""
        article = state.get("article") or {}
        try:
            meta = await self._ask.ask(
                schema=Meta,
                system=SEO,
                user=fence(
                    {
                        "заголовок": str(article.get("title", "")),
                        "лид": str(article.get("lead", "")),
                    },
                ),
                model=settings.news_checker_model,
            )
        except ModelRefusedError as exc:
            log.warning("news_seo_refused", error=str(exc)[:200])
            return {"failure": "seo_refused"}
        return {"meta": meta.model_dump()}


def _route(state: Draft) -> Literal["revise", "polish", "__end__"]:
    """Куда идти после сверки.

    Потолок кругов проверяется здесь, а не внутри доработки: узел не должен
    знать, сколько раз его уже звали, — это свойство маршрута, а не работы.
    """
    if state.get("failure"):
        return _STOP
    verdict = str((state.get("quality") or {}).get("verdict", "fail"))
    if verdict == "pass":
        return "polish"
    if verdict == "revise" and state.get("rounds", 0) < settings.news_revise_rounds:
        return "revise"
    return _STOP


def _after_write(state: Draft) -> Literal["extract", "__end__"]:
    """Отказ автора обрывает работу: разбирать нечего."""
    return _STOP if state.get("failure") else "extract"


def _build() -> Any:
    """Собирает граф.

    """

    async def write(state: Draft, config: RunnableConfig) -> dict[str, Any]:
        return await _editor(config).node_write(state)

    async def extract(state: Draft, config: RunnableConfig) -> dict[str, Any]:
        return await _editor(config).node_extract(state)

    def check(state: Draft, config: RunnableConfig) -> dict[str, Any]:
        return _editor(config).node_check(state)

    async def revise(state: Draft, config: RunnableConfig) -> dict[str, Any]:
        return await _editor(config).node_revise(state)

    async def polish(state: Draft, config: RunnableConfig) -> dict[str, Any]:
        return await _editor(config).node_polish(state)

    builder: Any = StateGraph(Draft)
    builder.add_node("write", write)
    builder.add_node("extract", extract)
    builder.add_node("check", check)
    builder.add_node("revise", revise)
    builder.add_node("polish", polish)
    builder.add_edge(START, "write")
    builder.add_conditional_edges("write", _after_write, ["extract", END])
    builder.add_edge("extract", "check")
    builder.add_conditional_edges("check", _route, ["revise", "polish", END])
    builder.add_edge("revise", "extract")
    builder.add_edge("polish", END)
    return builder.compile()


def _editor(config: RunnableConfig) -> Editor:
    """Редактор текущего прогона из конфигурации графа.

    Узлы обращаются к нему через конфигурацию, а не через замыкание: так граф
    остаётся описанием порядка, а не местом, где живёт состояние конкретного
    события. Тип аргумента здесь не формальность — LangGraph решает, передать
    ли узлу конфигурацию, по аннотации.
    """
    editor = (config.get("configurable") or {}).get("editor")
    if not isinstance(editor, Editor):
        raise TypeError("граф запущен без редактора")
    return editor


def _package_prompt(package: Package) -> str:
    """Пакет фактов в виде вопроса к автору."""
    body = json.dumps(package.as_prompt(), ensure_ascii=False, indent=1)
    return (
        f"{fence({'пакет': body}, limit=40_000)}\n\n"
        "Напиши заметку по пакету выше и ответь JSON по схеме. "
        "В used_evidence перечисли номера источников, на которые опёрся."
    )


def _revise_prompt(state: Draft, unsupported: list[str]) -> str:
    """Что переписать и почему."""
    article = state.get("article") or {}
    listed = "\n".join(f"- {item}" for item in unsupported) or "- (нет)"
    return fence(
        {
            "статья": str(article.get("body_md", "")),
            "не подтвердилось": listed,
        },
        limit=20_000,
    )
