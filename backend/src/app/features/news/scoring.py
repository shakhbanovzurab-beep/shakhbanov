"""Шаги 8–9 конвейера: во что мы верим и насколько это важно.

Оценка считается, а не выносится моделью. Модель отвечает на вопросы о
содержимом — что произошло, кто участвовал, насколько это меняет положение
дел, — но вес этих ответов и порог принадлежат коду. Иначе решение
«публиковать» зависит от того, в каком настроении оказалась языковая модель,
и объяснить его через месяц нечем.

**Чего здесь нет против проекта.** В исходной формуле значимости было
слагаемое `search_demand` — ищут ли это. Источника данных о частоте запросов у
нас нет: ни Google Ads API, ни платного поставщика в проекте не подключено.
Подставить вместо него выдумку было бы хуже, чем обойтись без него, поэтому
его вес перераспределён между значимостью участников и последствиями. Когда
появится поставщик, слагаемое вернётся — и вернётся с замером.
"""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Final

from app.core.config import settings
from app.features.news.filters import freshness
from app.features.news.models import NewsEvent
from app.features.news.triage import Verdict
from app.shared.enums import NewsDecision, NewsEventKind

#: Подтверждение по числу независимых организаций. Ступенями, а не формулой:
#: разница между одним голосом и двумя качественная, между тремя и четырьмя —
#: уже нет.
_BY_ORGS: Final[dict[int, float]] = {0: 0.0, 1: 0.35, 2: 0.70, 3: 0.90}
_MANY_ORGS: Final = 1.0

#: Официальный первоисточник о себе. Компания — лучший свидетель собственного
#: анонса, и требовать от неё подтверждения со стороны бессмысленно: сторона
#: узнает об этом от неё же.
_OFFICIAL_FLOOR: Final = 0.85

#: Сколько независимых организаций считается полной доказательной базой.
_ENOUGH_ORGS: Final = 3

#: Сколько связанных прошлых событий делает контекст достаточным.
_ENOUGH_RELATED: Final = 2

#: Ниже этого расхождения даты источников считаются согласными.
_DATE_TOLERANCE = timedelta(hours=12)


@dataclass(frozen=True, slots=True)
class Score:
    """Разбор оценки целиком.

    Хранится вместе с решением, потому что вопрос «почему эта новость не
    вышла» задают через месяц. Ответом обязан быть снимок чисел, а не
    пересказ: по составляющим видно, какой порог двигать, а какой ни при чём.
    """

    significance: float
    confidence: float
    freshness: float
    authority: float
    uniqueness: float
    total: float

    # Составляющие значимости — чтобы не пересчитывать их ради объяснения.
    entity_importance: float
    impact: float
    novelty: float
    trend: float

    # Сырые признаки, по которым сработали редакционные правила.
    independent_orgs: int
    has_official: bool
    #: Говорит ли официальный источник **о себе**. Блог NVIDIA, объявляющий о
    #: продукте партнёра, — первоисточник по форме и пересказ по существу, и
    #: поблажки первоисточника ему не положено.
    first_party: bool
    best_tier: int
    new_facts: int
    evidence_orgs: int
    related: int

    def as_dict(self) -> dict[str, object]:
        """Снимок для журнала решений."""
        return dict(asdict(self).items())


def corroboration(independent_orgs: int, *, has_official: bool) -> float:
    """Насколько событие подтверждено независимо."""
    by_orgs = _BY_ORGS.get(independent_orgs, _MANY_ORGS)
    return max(by_orgs, _OFFICIAL_FLOOR) if has_official else by_orgs


def date_agreement(event: NewsEvent) -> float:
    """Сходятся ли источники в том, когда это случилось.

    Расхождение в датах — признак, что часть участников пересказывает старое
    под сегодняшним числом. Считается долей участников, чья дата публикации
    не расходится с датой события больше допуска.
    """
    if event.event_at is None or not event.members:
        return 0.5
    dated = [
        member.candidate.published_at
        for member in event.members
        if member.candidate.published_at is not None
    ]
    if not dated:
        return 0.5
    agreed = sum(1 for at in dated if abs(at - event.event_at) <= _DATE_TOLERANCE)
    return agreed / len(dated)


def confidence(event: NewsEvent, authority: float) -> float:
    """Насколько мы уверены, что событие произошло так, как описано.

    Уверенность — про то, кто это сказал, а не про то, как складно написано.
    Поэтому в ней нет ни одного числа от модели: подтверждения, репутация
    источников и согласие дат.
    """
    return round(
        0.40 * corroboration(event.independent_orgs, has_official=event.has_official)
        + 0.35 * authority
        + 0.25 * date_agreement(event),
        4,
    )


def significance(
    *,
    entity_importance: float,
    impact: float,
    novelty: float,
    trend: float,
) -> float:
    """Насколько событие важно.

    Веса: кто участвует (0.35), что меняется (0.30), впервые ли это (0.22),
    разгорается ли тема (0.13). Первые два — почти две трети: событие важно
    прежде всего тем, кто его совершил и что оно меняет.
    """
    return round(
        0.35 * entity_importance + 0.30 * impact + 0.22 * novelty + 0.13 * trend,
        4,
    )


def uniqueness(*, evidence_orgs: int, related: int) -> float:
    """Есть ли нам что сказать сверх пересказа.

    Два признака. Разные организации в доказательной базе означают, что есть
    из чего собрать картину, а не переписать одну заметку. Связанные прошлые
    события означают контекст: без них статья будет пересказом, каким бы
    важным ни было событие.
    """
    breadth = min(evidence_orgs / _ENOUGH_ORGS, 1.0)
    context = min(related / _ENOUGH_RELATED, 1.0)
    return round(0.6 * breadth + 0.4 * context, 4)


@dataclass(frozen=True, slots=True)
class Signals:
    """Всё, что оценка берёт снаружи: из базы, из векторов, из реестра.

    Отдельным типом, а не россыпью аргументов: список растёт, и перепутать
    местами два числа от нуля до единицы слишком легко, чтобы полагаться на
    порядок.
    """

    entity_importance: float
    authority: float
    novelty: float
    trend: float
    evidence_orgs: int
    related: int
    first_party: bool = False


def assemble(
    event: NewsEvent,
    verdict: Verdict,
    signals: Signals,
    now: datetime | None = None,
) -> Score:
    """Собирает оценку события целиком."""
    moment = now or datetime.now(UTC)
    weight = significance(
        entity_importance=signals.entity_importance,
        impact=verdict.impact,
        novelty=signals.novelty,
        trend=signals.trend,
    )
    sure = confidence(event, signals.authority)
    fresh = round(freshness(event.event_at or event.first_seen_at, moment), 4)
    unique = uniqueness(evidence_orgs=signals.evidence_orgs, related=signals.related)
    total = round(
        0.30 * weight + 0.25 * sure + 0.20 * fresh + 0.15 * signals.authority + 0.10 * unique,
        4,
    )
    return Score(
        significance=weight,
        confidence=sure,
        freshness=fresh,
        authority=round(signals.authority, 4),
        uniqueness=unique,
        total=total,
        entity_importance=round(signals.entity_importance, 4),
        impact=verdict.impact,
        novelty=round(signals.novelty, 4),
        trend=round(signals.trend, 4),
        independent_orgs=event.independent_orgs,
        has_official=event.has_official,
        first_party=signals.first_party,
        best_tier=event.best_tier,
        new_facts=len(verdict.new_facts),
        evidence_orgs=signals.evidence_orgs,
        related=signals.related,
    )


def editorial_refusal(verdict: Verdict, score: Score) -> str | None:
    """Причина не писать, которая со временем не изменится.

    Проверяется раньше всего и сильнее порога: высокая оценка не делает
    статью из того, что статьёй не является. Каждый пункт отвечает на вопрос
    «что читатель узнает нового», и каждый раз ответ — ничего.

    Отказы отсюда окончательны, поэтому сюда попадает только то, чего не
    поправит ожидание. Ни род материала, ни отсутствие фактов в нём, ни
    сходство с уже написанным за час не меняются.
    """
    if verdict.kind is NewsEventKind.NOT_NEWS:
        return "not_news"
    if not verdict.new_facts:
        # Род события назван, а фактов нет: материал пересказывает чужое, не
        # добавляя ничего. Читателю такого текста узнать нечего.
        return "no_new_facts"
    return "repeats_ours" if score.novelty < settings.news_min_novelty else None


def nothing_to_add(event: NewsEvent, score: Score) -> bool:
    """Получится ли пересказ одной заметки.

    Проверяется **после** окна подтверждения, а не вместе с остальными
    отказами. Широта доказательной базы растёт ровно в этом окне: в первую
    минуту её нет ни у одного события, и ранняя проверка отвергала бы всё
    подряд за то, что подтверждения ещё не успели выйти.

    Из-под правила выведен анонс компании **о себе**: это первичный документ,
    а не чужая статья, и контекст к нему добавляем мы. Оговорка про «о себе»
    не придирка — на живом потоке в публикацию уезжали корпоративные блоги,
    рассказывающие о чужом продукте: первоисточник по форме, пересказ по
    существу.
    """
    if event.has_official and event.best_tier == 1 and score.first_party:
        return False
    return score.uniqueness < settings.news_min_uniqueness


def happened(event: NewsEvent, now: datetime) -> timedelta:
    """Сколько прошло с самого события.

    **Не то же самое, что «сколько мы за ним следим».** Различие стоило
    первого живого прогона: машину включили утром, в хранилище лежал вчерашний
    поток, и событие девятнадцатичасовой давности с двумя независимыми
    подтверждениями ушло ждать подтверждений ещё на шесть часов — потому что
    *увидели* мы его сорок минут назад.

    Окно подтверждения меряется возрастом события в мире: подтверждения
    появляются от часа публикации, а не от часа, когда мы включились. Возраст
    нашего наблюдения тоже нужен, но для другого вопроса — «мы следим сутки, и
    никто не подтвердил», — и там он и остался.

    Даты публикации может не быть; тогда лучшее, что известно, — когда мы это
    впервые увидели.
    """
    return now - (event.event_at or event.first_seen_at)


def window(event: NewsEvent, now: datetime) -> timedelta:
    """Сколько ждать подтверждений.

    Окно существует потому, что в момент первой публикации подтверждений
    физически ещё нет: агентство выйдет через двадцать минут. Без явного
    ожидания система либо публикует неподтверждённое, либо отвергает всё.

    Срочное событие ждёт меньше — но **ждёт**: официальный анонс тоже бывает
    отозван через час.
    """
    breaking = (
        event.has_official
        and event.best_tier == 1
        and happened(event, now) < timedelta(hours=1)
    )
    return timedelta(minutes=settings.news_breaking_window_min if breaking else 0) or timedelta(
        hours=settings.news_window_h,
    )


def _significant(score: Score) -> bool:
    """Достаточно ли событие важно, независимо от того, кто о нём сказал.

    Проверяется отдельно от итоговой оценки, потому что итог усредняет. У
    официального источника уверенность, авторитет и свежесть близки к
    максимуму сами по себе — это 0.60 веса, — и мелочь из корпоративного
    блога перешагивала общий порог при значимости в треть.
    """
    return score.significance >= settings.news_min_significance


def _by_threshold(event: NewsEvent, score: Score) -> tuple[NewsDecision, str]:
    """Решение по числам — когда редакционных возражений не осталось."""
    ready = (
        score.total >= settings.news_publish_score
        and score.confidence >= settings.news_publish_confidence
        and event.independent_orgs >= settings.news_min_orgs
        and _significant(score)
    )
    if ready:
        return NewsDecision.PUBLISH, "score"
    if score.total >= settings.news_hold_score:
        return NewsDecision.HOLD, "below_threshold"
    return NewsDecision.REJECT, "low_score"


def decide(
    event: NewsEvent,
    verdict: Verdict,
    score: Score,
    now: datetime,
) -> tuple[NewsDecision, str]:
    """Что делать с событием и почему.

    Порядок проверок — это и есть правила. Редакционный отказ раньше порога:
    высокая оценка не делает статью из рекламы конференции. Окно подтверждения
    раньше публикации: событие, о котором сказал один, ещё не новость.
    """
    refusal = editorial_refusal(verdict, score)
    if refusal is not None:
        return NewsDecision.REJECT, refusal

    # Сколько мы следим — про наше терпение: следим сутки, никто не
    # подтвердил, пора закрывать. Сколько прошло с события — про чужие
    # редакции: подтверждения выходят от часа публикации. Это разные часы, и
    # путать их нельзя.
    watched = now - event.first_seen_at
    if watched > timedelta(hours=settings.news_max_tracking_h):
        return NewsDecision.REJECT, "stale_unconfirmed"

    # Официальный анонс снимает требование подтверждения, но не порог
    # значимости. «Одного официального достаточно» — про то, кто свидетель, а
    # не про то, важно ли событие: корпоративный блог публикует и рекламу.
    official_alone = (
        event.has_official
        and event.best_tier == 1
        and score.first_party
        and score.confidence >= settings.news_official_confidence
        and score.total >= settings.news_publish_score
        and _significant(score)
    )
    if official_alone:
        return NewsDecision.PUBLISH, "official_source"
    # Окно ждёт подтверждений, и когда они пришли, ждать больше нечего.
    # Решение владельца 12 октября — получать новости первыми: прежде событие
    # с тремя независимыми изданиями за двадцать минут всё равно ждало шесть
    # часов от события и выходило, когда о нём написали все. Требование двух
    # независимых организаций не снято — оно и есть условие досрочного выхода.
    corroborated = event.independent_orgs >= settings.news_min_orgs
    if not corroborated and happened(event, now) < window(event, now):
        return NewsDecision.HOLD, "corroboration_window"
    if nothing_to_add(event, score):
        return NewsDecision.REJECT, "nothing_to_add"
    return _by_threshold(event, score)
