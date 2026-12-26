"""Шаг 5 конвейера: событие ли это и какого рода.

Первый шаг, где вообще появляется модель, — и появляется она дешёвая. До сюда
доходит около четверти найденного, а решать за деньги имеет смысл только то,
чего нельзя решить счётом.

Модель отвечает на вопросы о содержимом и ни на что больше. Публиковать или
нет, она не решает, источники не выбирает, доверие не меняет, в базу не пишет
и в сеть не ходит. Её ответ — такой же вход для порога, как свежесть или
число подтверждений.

Главный вопрос шага — не «о чём текст», а **«произошло ли что-нибудь»**.
«Компания выпустила модель» и «компания прокомментировала выпуск модели»
отличаются не словами, а наличием события, и дешёвых признаков для этого
различия нет.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Final

import httpx
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.features.news.llm import ModelRefusedError, Structured
from app.features.news.models import NewsEvent
from app.features.news.prompts import fence
from app.shared.enums import NewsEventKind

log = get_logger(__name__)

#: Сколько знаков каждого источника уходит в вопрос. Голова статьи содержит
#: то, что произошло; хвост — контекст и «читайте также», и платить за него
#: незачем.
EXCERPT: Final = 2_500

#: Сколько источников события показываем. Больше трёх не нужно: если из трёх
#: не видно, что произошло, не увидит и пятый.
MAX_SOURCES: Final = 3

SYSTEM: Final = """\
Ты редакционный аналитик технологического издания. Разбери материал и ответь,
произошло ли событие.

Событие — это изменение в мире: что-то выпущено, куплено, запрещено, сломано,
доказано, профинансировано. Мнение, обзор, подборка, реклама мероприятия и
рассуждение о будущем событием не являются.

Как выбрать kind:
* launch — выпущено, открыто, стало доступно;
* research — опубликован результат, метод, измерение;
* funding — раунд, поглощение, оценка, выход на биржу;
* policy — закон, иск, расследование, запрет, разрешение;
* incident — утечка, взлом, сбой, отзыв, опровержение;
* partnership — соглашение, контракт, интеграция между компаниями;
* personnel — назначение, уход, сокращение;
* rumor — о намерении, переговорах или планах, которые ещё не состоялись,
  либо со ссылкой на неназванных людей, знакомых с ситуацией;
* not_news — мнение, обзор, подборка, реклама, рассуждение.

Примеры:
* «Anthropic выпустила Claude Opus 5, доступна в API» — launch;
* «OpenAI купила Glass Imaging за $300 млн, сообщает WSJ» — funding, потому
  что сделка состоялась и издание названо. Ссылка на другое издание слухом
  материал не делает.
* «Meta ведёт переговоры о лицензировании Gemini, говорят три источника» —
  rumor: переговоры не завершены, источники не названы;
* «Еврокомиссия начала разбирательство против поставщика ИИ» — policy;
* «Мы протестировали блок питания AZZA на 750 Вт» — not_news;
* «Осталось 5 дней, чтобы получить стенд на конференции» — not_news.

Остальные поля:
* new_facts — что становится известно из материала: что произошло, с кем,
  когда, за какую сумму, какие числа названы. Пересказ чужого сообщения тоже
  несёт факты. Пусто только у мнения, обзора и рекламы.
* actors — кто действовал; subjects — с чем действие произошло. Имена
  переноси как в тексте, не переводи и не раскрывай сокращения.
* event_date — когда произошло событие, если дата названа в тексте. Иначе
  null. Не выводи её из даты публикации и не бери из своих знаний.
* impact — насколько это меняет положение дел в отрасли. Оценивай
  последствия, а не громкость подачи:
  0.9–1.0 — меняет для всех: новая передовая модель, запрет технологии,
            крах или поглощение крупного игрока;
  0.6–0.8 — важно для сегмента: сильная модель второго эшелона, крупный
            контракт, решение регулятора по конкретной компании;
  0.3–0.5 — важно одной компании и её клиентам: покупка небольшой команды,
            обновление продукта, раунд среднего размера;
  0.1–0.2 — мелочь: правка интерфейса, локальный сбой, кадровая перестановка
            ниже уровня руководства.
* gist — одно предложение по-русски о том, что произошло. Без оценок и слов
  «революционный», «прорыв», «меняет всё».

Отвечай только JSON по схеме."""


class Verdict(BaseModel):
    """Что дешёвая модель разглядела в материале."""

    kind: NewsEventKind
    gist: str = Field(max_length=400)
    actors: list[str] = Field(default_factory=list, max_length=8)
    subjects: list[str] = Field(default_factory=list, max_length=8)
    event_date: date | None = None
    impact: float = Field(ge=0.0, le=1.0)
    new_facts: list[str] = Field(default_factory=list, max_length=8)

    @property
    def is_news(self) -> bool:
        """Произошло ли что-нибудь.

        Пустой список нового — это тоже «ничего не произошло», даже когда род
        события назван: материал, из которого не узнаёшь ни одного факта,
        пересказывает чужое.
        """
        return self.kind is not NewsEventKind.NOT_NEWS and bool(self.new_facts)


#: Насколько дата от модели может опережать то, что мы знали. Событие,
#: датированное позже собственной публикации, — ошибка разбора.
_AHEAD: Final = timedelta(hours=12)

#: Насколько она может отставать. Издание пишет о вчерашнем и позавчерашнем;
#: дата на неделю раньше публикации означает, что модель взяла год из своих
#: знаний, а не из текста, — и свежесть от этого обнулилась бы.
_BEHIND: Final = timedelta(days=7)


def _dated(said: date | None, known: datetime | None) -> datetime | None:
    """Дата события от модели, если ей можно верить.

    Проверка нужна не из недоверия вообще, а по наблюдению: модель охотно
    достаёт дату из собственных знаний, когда в тексте её нет. Одна такая
    дата обнуляет свежесть и хоронит настоящую новость.
    """
    if said is None:
        return None
    moment = datetime.combine(said, datetime.min.time(), tzinfo=UTC)
    if known is None:
        return moment
    return moment if -_BEHIND <= moment - known <= _AHEAD else None


def _question(texts: list[tuple[str, str]]) -> str:
    """Вопрос к модели: чужой текст в ограде плюс инструкция."""
    blocks = {f"источник-{index}: {name}": text for index, (name, text) in enumerate(texts, 1)}
    return (
        f"{fence(blocks, limit=EXCERPT)}\n\n"
        "Разбери материал выше и ответь JSON по схеме. "
        f"Сегодня {datetime.now(UTC):%Y-%m-%d}."
    )


class Triage:
    """Разбор события дешёвой моделью."""

    def __init__(self, session: AsyncSession, client: httpx.AsyncClient | None = None) -> None:
        self._session = session
        self._ask = Structured(client)

    @property
    def spent_usd(self) -> float:
        """Во что обошёлся триаж этого прогона — по ответам провайдера."""
        return self._ask.spent_usd

    async def run(self, event: NewsEvent, texts: list[tuple[str, str]]) -> Verdict | None:
        """Разбирает одно событие и записывает разобранное.

        Возвращает None, если модель не ответила по схеме: это отказ шага, а не
        вердикт «не новость». Разница существенна — отказ можно повторить
        позже, а «не новость» закрывает событие навсегда.
        """
        if not texts:
            return None
        try:
            verdict = await self._ask.ask(
                schema=Verdict,
                system=SYSTEM,
                user=_question(texts[:MAX_SOURCES]),
            )
        except ModelRefusedError as exc:
            log.warning("news_triage_refused", event_id=str(event.id), error=str(exc)[:200])
            return None

        event.kind = verdict.kind
        event.gist = verdict.gist[:400]
        event.triaged_at = datetime.now(UTC)
        dated = _dated(verdict.event_date, event.event_at)
        if dated is not None:
            event.event_at = dated
        log.info(
            "news_triaged",
            event_id=str(event.id),
            kind=verdict.kind.value,
            impact=verdict.impact,
            facts=len(verdict.new_facts),
        )
        return verdict
