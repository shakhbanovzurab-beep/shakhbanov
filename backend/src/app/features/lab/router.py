"""Эндпоинты интерактивной учебной среды.

Пути и методы вшиты в клиент (`frontend/src/features/lab/api/http.ts`) и
менять их нельзя: интерфейс переключается на настоящий бэкенд одной
переменной окружения, а не правкой компонентов.

Исполнение здесь только вызывается — живёт оно за швом `LabRunner`. Пока
изолированное окружение не подключено, запуск отвечает ошибкой с говорящим
`ename`, а не исполняет присланный код в процессе API.
"""

from collections.abc import AsyncIterable
from typing import Annotated, cast
from uuid import uuid4

from fastapi import APIRouter, Depends, Path, Query
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.core.deps import RedisDep, SessionDep
from app.core.errors import DomainError, NotFoundError
from app.core.logging import get_logger
from app.core.ratelimit import LabRateLimit
from app.features.lab.dataset_schemas import DatasetSchema, DatasetSummary
from app.features.lab.identity import IdentityDep
from app.features.lab.models import Exercise
from app.features.lab.schemas import (
    CheckRequest,
    CheckVerdict,
    CommRequest,
    ExecuteRequest,
    ExecutionResult,
    ExerciseRead,
    InputAccepted,
    InputRequest,
    LabLanguage,
    LabLeoReply,
    LabLeoRequest,
)
from app.features.lab.service import LabService
from app.features.lab.sessions import SessionRegistry
from app.features.leo.blocks import TextBlock
from app.shared.context import ContextDep
from app.shared.enums import Locale

log = get_logger(__name__)

router = APIRouter(prefix="/lab", tags=["lab"])

DatasetIdPath = Annotated[str, Path(min_length=1, max_length=64)]
ExerciseSlugPath = Annotated[str, Path(min_length=1, max_length=128)]


def get_service(redis: RedisDep, session: SessionDep) -> LabService:
    """Зависимость: сервис учебной среды с исполнителями, сессиями и базой.

    База нужна проверке решения: задания и эталоны живут в таблице, а не в
    моке фронтенда, откуда они когда-то уезжали в браузер вместе с ответами.
    """
    return LabService(sessions=SessionRegistry(redis), db=session)


ServiceDep = Annotated[LabService, Depends(get_service)]


OwnerDep = IdentityDep


def _for_language(payload: ExecuteRequest, language: LabLanguage) -> ExecuteRequest:
    """Сверяет язык в теле с адресом, по которому запрос пришёл.

    Расходиться им нельзя. Адрес выбирает клиент, и тихо исполнить Python по
    адресу SQL значило бы спрятать его ошибку за ошибкой языка. Поток
    `/execute/stream` — один на три языка, там язык выбирает тело.
    """
    if payload.language != language:
        raise DomainError(
            f"Адрес ждёт язык «{language}», а в теле запроса «{payload.language}»",
            code="lab_language_mismatch",
        )
    return payload


@router.post("/execute/python", summary="Запустить Python", dependencies=[LabRateLimit])
async def execute_python(
    payload: ExecuteRequest,
    service: ServiceDep,
    owner: OwnerDep,
) -> ExecutionResult:
    """Выполняет код ячейки в песочнице учебной сессии."""
    return await service.execute(_for_language(payload, "python"), owner)


@router.post("/execute/sql", summary="Выполнить SQL", dependencies=[LabRateLimit])
async def execute_sql(
    payload: ExecuteRequest,
    service: ServiceDep,
    owner: OwnerDep,
) -> ExecutionResult:
    """Выполняет запрос против учебной базы, открытой только на чтение."""
    return await service.execute(_for_language(payload, "sql"), owner)


@router.post("/execute/pyspark", summary="Запустить PySpark", dependencies=[LabRateLimit])
async def execute_pyspark(
    payload: ExecuteRequest,
    service: ServiceDep,
    owner: OwnerDep,
) -> ExecutionResult:
    """Запускает задачу PySpark против учебного озера данных."""
    return await service.execute(_for_language(payload, "pyspark"), owner)


@router.post(
    "/execute/stream",
    response_class=EventSourceResponse,
    summary="Ход выполнения потоком",
    dependencies=[LabRateLimit],
)
async def execute_stream(
    payload: ExecuteRequest,
    service: ServiceDep,
    owner: OwnerDep,
) -> AsyncIterable[ServerSentEvent]:
    """Отдаёт ход выполнения событиями `started` → `output`* → `done`.

    Имя события дублируется в теле: разбор на фронте отдаёт наружу один
    `data`, и союз `ExecutionChunk` различается полем внутри него, а не
    полем `event:` протокола.
    """
    async for chunk in service.stream(payload, owner):
        yield ServerSentEvent(data=chunk.model_dump(by_alias=True), event=chunk.event)


@router.post("/comm", summary="Сообщение виджету", dependencies=[LabRateLimit])
async def widget_comm(
    payload: CommRequest,
    service: ServiceDep,
    owner: OwnerDep,
) -> ExecutionResult:
    """Передаёт сообщение виджету в песочницу читателя.

    Вторая половина канала виджетов: ползунок в браузере двигает значение
    модели в ядре, а обработчик читателя отвечает — печатью, обновлением
    других виджетов или ошибкой. Всё это возвращается тем же составом
    вывода, что и обычный запуск.
    """
    return await service.comm(payload, owner)


@router.post("/input", summary="Ответ на ввод с клавиатуры", dependencies=[LabRateLimit])
async def answer_input(
    payload: InputRequest,
    service: ServiceDep,
    owner: OwnerDep,
) -> InputAccepted:
    """Отдаёт ячейке то, что читатель набрал в ответ на `input()`.

    Отдельным запросом, потому что ячейка в этот момент уже считается и её
    поток занят выводом. Ответ не начинает ячейку заново — он продолжает ту,
    что остановилась на вопросе.
    """
    return InputAccepted(delivered=await service.answer(payload, owner))


@router.get("/exercises", summary="Задания курса или материала")
async def list_exercises(
    service: ServiceDep,
    course: Annotated[str | None, Query(max_length=128)] = None,
    article: Annotated[str | None, Query(max_length=200)] = None,
) -> list[ExerciseRead]:
    """Задания, отобранные по курсу или материалу.

    Витрина и статья берут условия отсюда, а не из своей копии: копия
    разошлась бы с базой, и агент указывал бы читателю на задание, которого
    тот не видит.
    """
    return [public(item) for item in await service.exercises(course=course, article=article)]


@router.get("/exercises/{slug}", summary="Условие задания")
async def read_exercise(slug: ExerciseSlugPath, service: ServiceDep) -> ExerciseRead:
    """Отдаёт условие, заготовку и подсказки.

    Эталонного решения, правил проверки и признака порядка строк в схеме
    ответа нет вовсе — не «отфильтрованы», а отсутствуют: то, чего в модели
    ответа нет, утечь не может.
    """
    exercise = await service.exercise(slug)
    if exercise is None:
        raise NotFoundError("Задание не найдено")
    return public(exercise)


def public(exercise: Exercise) -> ExerciseRead:
    """Задание в том виде, в каком оно уходит наружу.

    Поля перечислены поимённо, а не скопированы с модели. Так видно каждое,
    что уходит, и `solution` в этот список не попадёт по недосмотру. `id`
    наружу — это slug: им задание адресуют статья, фронтенд и агент, а UUID
    остаётся внутренним ключом.
    """
    return ExerciseRead(
        id=exercise.slug,
        # Столбец — обычная строка; допустимые значения задаёт контракт среды.
        language=cast("LabLanguage", exercise.language),
        title=exercise.title,
        statement=exercise.statement,
        requirements=exercise.requirements,
        starter_code=exercise.starter_code,
        dataset_id=exercise.dataset_id,
        hints=exercise.hints,
        timeout_ms=exercise.timeout_ms,
        course=exercise.course,
        article_slug=exercise.article_slug,
    )


@router.post("/exercises/check", summary="Проверить решение", dependencies=[LabRateLimit])
async def check_exercise(
    payload: CheckRequest,
    service: ServiceDep,
    owner: OwnerDep,
) -> CheckVerdict:
    """Разбирает решение по пунктам задания.

    Эталонное решение и правила проверки наружу не уходят ни в каком виде:
    ответ содержит только вердикт, разбор и подсказку.
    """
    return await service.check(payload, owner)


# Ответ Leo внутри лаборатории собирает агент — тот же, что отвечает в чате, и
# теми же инструментами. Пока канал не проложен, вопрос не остаётся без
# ответа: читателю говорят, куда идти сейчас, — на языке его версии сайта.
LEO_UNAVAILABLE: dict[Locale, str] = {
    Locale.RU: (
        "Разбор заданий в лаборатории ещё не подключён. "
        "Спросите в чате Leo — там я отвечаю по материалам блога."
    ),
    Locale.EN: (
        "Exercise help in the lab is not connected yet. "
        "Ask in the Leo chat — there I answer from the blog's posts."
    ),
}


@router.post("/leo/ask", summary="Спросить Leo о задании", dependencies=[LabRateLimit])
async def ask_leo(payload: LabLeoRequest, ctx: ContextDep) -> LabLeoReply:
    """Отвечает блоками на вопрос про данные, задание или ошибку."""
    del payload
    return LabLeoReply(id=uuid4().hex, blocks=[TextBlock(text=LEO_UNAVAILABLE[ctx.locale])])


@router.get("/datasets", summary="Наборы данных курса")
async def list_datasets(
    service: ServiceDep,
    course: Annotated[str | None, Query(max_length=128)] = None,
) -> list[DatasetSummary]:
    """Карточки наборов без схемы: список грузится одним запросом."""
    return service.datasets(course)


@router.get("/datasets/{dataset_id}/schema", summary="Схема набора данных")
async def read_dataset_schema(dataset_id: DatasetIdPath, service: ServiceDep) -> DatasetSchema:
    """Таблицы, связи, файлы и оговорки набора — слой знаний для Leo."""
    return await service.dataset_schema(dataset_id)
