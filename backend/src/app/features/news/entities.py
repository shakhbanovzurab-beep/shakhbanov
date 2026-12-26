"""Нормализация имён: кто на самом деле участвует в событии.

Кластеризация работает с именами как есть в тексте — ей важно только, что
«Z.ai» в двух заметках это одно слово. Дальше по конвейеру этого мало: чтобы
сказать, насколько событие важно, нужно знать, что «Open AI», «OpenAI» и
«ChatGPT maker» — один участник, и что этот участник наверху шкалы.

Отсюда реестр. Он маленький, меняется редко и читается целиком: семьдесят с
лишним строк проще держать в памяти прогона, чем ходить в базу за каждым
именем.

Незнакомое имя не ошибка. Стартап, о котором пишут впервые, значимости не
имеет — и это верно по существу: новостью его делает содержание, а не
название.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.news.entity_models import NewsEntity, NewsEventEntity
from app.features.news.models import NewsEvent

#: Значимость имени, которого нет в реестре. Не ноль: незнакомое имя всё же
#: имя, и событие с ним отличается от события без единого участника.
UNKNOWN_IMPORTANCE: Final = 0.30

#: Роли участника в событии.
ACTOR: Final = "actor"
SUBJECT: Final = "subject"
MENTION: Final = "mention"


@dataclass(frozen=True, slots=True)
class Known:
    """Найденный в реестре участник."""

    entity_id: object
    name: str
    importance: float


class Registry:
    """Реестр имён, загруженный на время прогона."""

    def __init__(self, rows: list[NewsEntity]) -> None:
        # Ключ — псевдоним в нижнем регистре. Самих имён в словаре нет: имя
        # входит в собственный список псевдонимов при заведении, и хранить
        # его дважды значит завести второй источник истины.
        self._by_alias: dict[str, Known] = {}
        for row in rows:
            known = Known(entity_id=row.id, name=row.name, importance=row.importance)
            for alias in row.aliases:
                self._by_alias.setdefault(alias.lower(), known)

    @classmethod
    async def load(cls, session: AsyncSession) -> "Registry":
        """Читает реестр целиком."""
        rows = await session.scalars(select(NewsEntity))
        return cls(list(rows.all()))

    def find(self, name: str) -> Known | None:
        """Участник по имени из текста или None, если такого не знаем."""
        return self._by_alias.get(name.strip().lower())

    def importance(self, names: list[str]) -> float:
        """Значимость набора имён — по самому важному из них.

        Максимум, а не сумма и не среднее: в событии «OpenAI и безымянный
        стартап» важен OpenAI, и разбавлять его вторым участником неверно.
        Среднее к тому же наказывало бы за подробность — чем больше имён
        нашлось, тем ниже была бы оценка.
        """
        found = [self.find(name) for name in names]
        weights = [item.importance for item in found if item is not None]
        return max(weights) if weights else UNKNOWN_IMPORTANCE


def link(
    event: NewsEvent,
    registry: Registry,
    *,
    actors: list[str],
    subjects: list[str],
    existing: Sequence[NewsEventEntity] = (),
) -> list[NewsEventEntity]:
    """Связывает событие с участниками из реестра.

    Роль важна не для красоты: событие **об** OpenAI и событие, где OpenAI
    лишь упомянут, — разные новости, и перелинковка по упоминанию собирает
    страницу ни о чём.

    **Событие оценивается не один раз, и это обычный путь,** а не редкость:
    не написалось сейчас — вернулось в отслеживание и оценивается снова, когда
    доказательств станет больше. Первая редакция заводила связи заново, и
    вторая оценка падала на первичном ключе `(event_id, entity_id)` — прогон
    обрывался на том самом событии, ради которого и затевался.

    Поэтому связи сверяются с уже записанными. Роль при этом повышается, но
    не понижается: имя, однажды встреченное действующим, действующим и
    остаётся — по той же причине, по которой действующий важнее упомянутого
    внутри одной оценки.
    """
    seen: dict[object, str] = {}
    for role, names in ((ACTOR, actors), (SUBJECT, subjects)):
        for name in names:
            known = registry.find(name)
            if known is None:
                continue
            # Действующий важнее того, с кем действие произошло: имя,
            # встреченное в обеих ролях, остаётся действующим.
            if seen.get(known.entity_id) != ACTOR:
                seen[known.entity_id] = role

    # Ключ — `object`, как и в реестре: `Known.entity_id` объявлен так,
    # чтобы модуль не знал о типе первичного ключа модели.
    known_rows: dict[object, NewsEventEntity] = {row.entity_id: row for row in existing}
    fresh: list[NewsEventEntity] = []
    for entity_id, role in seen.items():
        row = known_rows.get(entity_id)
        if row is None:
            fresh.append(NewsEventEntity(event_id=event.id, entity_id=entity_id, role=role))
        elif role == ACTOR and row.role != ACTOR:
            row.role = ACTOR
    return fresh
