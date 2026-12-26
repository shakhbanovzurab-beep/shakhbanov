"""Личные копии учебных баз: место, где читателю можно писать.

Общие базы открыты только на чтение, и это не изменится: они общие, и запись
одного портила бы разбор остальным. Но учиться на `INSERT`, `DELETE` и `DROP`
надо — и учиться на настоящей базе, а не на её описании. Поэтому у читателя,
который пишет, появляется своя копия набора.

Копия — отдельная база, а не схема в общей. Схема потребовала бы роли на
каждого читателя и держалась бы на грантах внутри одного каталога, где всякий
видит имена соседей. База — граница, которую не обойти изнутри SQL вовсе:
межбазовых ссылок в PostgreSQL нет, а расширения, которые их дают, ставятся
только суперпользователем, которым здесь не является никто.

Живёт копия сутки. Не потому, что через сутки она портится, а потому, что
учебная правка ценна ровно в тот вечер, когда её сделали: назавтра читатель
приходит к чистому набору и повторяет разбор с начала. Срок жёсткий и виден
читателю в сообщении при создании — молчаливое исчезновение данных было бы
хуже, чем их отсутствие.
"""

import asyncio
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

import asyncpg

from app.core.logging import get_logger
from app.features.lab.limits import (
    WORKSPACE_TTL_HOURS,
    WORKSPACES_PER_OWNER,
    WORKSPACES_TOTAL,
)

log = get_logger(__name__)

# Приставка имени копии. По ней уборка отличает копии от учебных баз: удалять
# она вправе только их, и ошибка в шаблоне имени не должна стоить набора.
PREFIX: Final = "lab__"
# Приставка шаблона. Шаблон — слепок общей базы, из которого поднимаются
# копии; подключаться к нему нельзя никому, иначе копия не снимется.
TEMPLATE_SUFFIX: Final = "__tpl"
# Отпечаток читателя в имени базы. Владелец приходит снаружи — из cookie и
# заголовков, — и подставлять его в имя объекта на сервере нельзя.
FINGERPRINT_CHARS: Final = 12
# Метка в описании базы: по ней видно, что это копия и когда она заведена.
# Хранится в самой базе, а не в кэше: переживает перезапуск API и Redis, и
# уборка не зависит от того, помнит ли кто-то о существовании копии.
MARK: Final = "lab-workspace"


class WorkspaceLimitError(RuntimeError):
    """Копий больше, чем стенд готов держать."""


@dataclass(frozen=True, slots=True)
class Workspace:
    """Личная копия набора: имя базы и когда она заведена."""

    name: str
    dataset: str
    created_at: datetime

    @property
    def age_hours(self) -> float:
        """Сколько часов копия живёт."""
        return (datetime.now(UTC) - self.created_at).total_seconds() / 3600


def fingerprint(owner: str) -> str:
    """Отпечаток читателя для имени базы."""
    return hashlib.sha256(owner.encode()).hexdigest()[:FINGERPRINT_CHARS]


def workspace_name(dataset_id: str, owner: str) -> str:
    """Имя личной копии набора у этого читателя."""
    return f"{PREFIX}{dataset_id}__{fingerprint(owner)}"


def template_name(dataset_id: str) -> str:
    """Имя шаблона набора, из которого снимается копия."""
    return f"{dataset_id}{TEMPLATE_SUFFIX}"


class Workspaces:
    """Копии наборов: заведение, поиск и уборка по сроку.

    Соединение под ролью-создателем открывается на время операции и
    закрывается: копии заводятся редко, а держать открытым доступ с правом
    `CREATEDB` всё время работы стенда незачем.
    """

    def __init__(self, keeper_dsn: str) -> None:
        self._dsn = keeper_dsn
        self._lock = asyncio.Lock()

    async def find(self, dataset_id: str, owner: str) -> str | None:
        """Имя копии, если она уже заведена."""
        name = workspace_name(dataset_id, owner)
        async with self._connect() as connection:
            found = await connection.fetchval(
                "SELECT 1 FROM pg_database WHERE datname = $1",
                name,
            )
        return name if found else None

    async def ensure(self, dataset_id: str, owner: str) -> str:
        """Заводит копию набора, если её ещё нет, и возвращает имя базы.

        Замок на процесс: два запроса читателя, пришедшие разом, иначе
        начали бы копировать одну и ту же базу дважды. Второй всё равно
        получил бы отказ от PostgreSQL, но заплатив за это минутой ожидания.
        """
        name = workspace_name(dataset_id, owner)
        async with self._lock, self._connect() as connection:
            if await connection.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", name):
                return name
            await self._check_room(connection, owner)
            template = template_name(dataset_id)
            if not await connection.fetchval(
                "SELECT 1 FROM pg_database WHERE datname = $1 AND datistemplate",
                template,
            ):
                message = f"для набора «{dataset_id}» не снят шаблон"
                raise WorkspaceLimitError(message)

            # Имена собраны из идентификатора набора и отпечатка владельца —
            # ни одно не приходит от клиента как есть. Кавычки всё равно
            # ставятся: параметров в `CREATE DATABASE` не бывает, и правило
            # «идентификатор всегда в кавычках» дешевле исключений.
            await connection.execute(
                f'CREATE DATABASE "{name}" TEMPLATE "{template}" OWNER lab_author',
            )
            await connection.execute(f'REVOKE ALL ON DATABASE "{name}" FROM PUBLIC')
            await connection.execute(f'GRANT CONNECT ON DATABASE "{name}" TO lab_author')
            await connection.execute(
                f"COMMENT ON DATABASE \"{name}\" IS '{MARK}|{datetime.now(UTC).isoformat()}'",
            )
        log.info("lab_workspace_created", dataset=dataset_id, database=name)
        return name

    async def drop(self, dataset_id: str, owner: str) -> bool:
        """Убирает копию читателя. Возвращает, было ли что убирать."""
        return await self._drop(workspace_name(dataset_id, owner))

    async def sweep(self) -> int:
        """Убирает копии, которым больше суток.

        Возраст читается из описания самой базы: копия без метки времени
        считается древней и убирается — метку ставит только создание, и её
        отсутствие означает прерванное создание, а не молодость.
        """
        removed = 0
        for workspace in await self.listed():
            if workspace.age_hours < WORKSPACE_TTL_HOURS:
                continue
            if await self._drop(workspace.name):
                removed += 1
                log.info(
                    "lab_workspace_expired",
                    database=workspace.name,
                    age_hours=round(workspace.age_hours, 1),
                )
        return removed

    async def listed(self) -> list[Workspace]:
        """Все живые копии стенда."""
        async with self._connect() as connection:
            rows = await connection.fetch(
                """
                SELECT datname, shobj_description(oid, 'pg_database') AS note
                FROM pg_database
                WHERE datname LIKE $1
                """,
                f"{PREFIX}%",
            )
        return [_described(row["datname"], row["note"]) for row in rows]

    async def _drop(self, name: str) -> bool:
        """Удаляет копию по имени. Чужое имя сюда не попадёт: проверка здесь."""
        if not name.startswith(PREFIX):  # pragma: no cover — защита от опечатки
            message = f"«{name}» не похоже на личную копию"
            raise ValueError(message)
        async with self._connect() as connection:
            if not await connection.fetchval(
                "SELECT 1 FROM pg_database WHERE datname = $1",
                name,
            ):
                return False
            # FORCE обрывает соединения читателя: его пул мог остаться
            # открытым, и без этого удаление ждало бы до конца суток.
            await connection.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
        return True

    async def _check_room(self, connection: asyncpg.Connection, owner: str) -> None:
        """Отказывает, когда копий уже слишком много.

        Два потолка, и оба нужны. Личный не даёт одному читателю занять диск
        копиями всех наборов подряд; общий не даёт этого сделать всем вместе.
        """
        mine = f"{PREFIX}%__{fingerprint(owner)}"
        owned = await connection.fetchval(
            "SELECT count(*) FROM pg_database WHERE datname LIKE $1",
            mine,
        )
        if owned >= WORKSPACES_PER_OWNER:
            message = (
                f"у вас уже {owned} личных копий — больше {WORKSPACES_PER_OWNER} стенд не держит. "
                "Освободите место: «%%sql --dataset … --reset» вернёт набор к исходному."
            )
            raise WorkspaceLimitError(message)

        total = await connection.fetchval(
            "SELECT count(*) FROM pg_database WHERE datname LIKE $1",
            f"{PREFIX}%",
        )
        if total >= WORKSPACES_TOTAL:
            message = (
                "личных копий на стенде сейчас столько, сколько он держит. "
                "Попробуйте через несколько минут: копии живут сутки и освобождаются сами."
            )
            raise WorkspaceLimitError(message)

    def _connect(self) -> "_Connection":
        """Соединение под ролью-создателем на время одной операции."""
        return _Connection(self._dsn)


class _Connection:
    """Одноразовое соединение к служебной базе под ролью-создателем."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._connection: asyncpg.Connection | None = None

    async def __aenter__(self) -> asyncpg.Connection:
        """Открывает соединение."""
        self._connection = await asyncpg.connect(self._dsn)
        return self._connection

    async def __aexit__(self, *_: object) -> None:
        """Закрывает его в любом случае."""
        if self._connection is not None:
            await self._connection.close()


async def keep_clean(workspaces: Workspaces | None, interval_seconds: float) -> None:
    """Убирает просроченные копии, пока живёт приложение.

    Отдельной задачей, а не по расписанию воркера: копия — объект учебного
    кластера, о котором знает только этот модуль, и заводить ради неё запись в
    очереди задач значило бы разносить одно знание по двум местам.

    Сбой уборки не гасит цикл: недоступная база через минуту может ответить, а
    остановившийся сборщик молчит до перезапуска — и копии живут вечно.
    """
    if workspaces is None:
        return
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            removed = await workspaces.sweep()
        except (asyncpg.PostgresError, OSError) as error:
            log.warning("lab_workspace_sweep_failed", error=type(error).__name__)
            continue
        if removed:
            log.info("lab_workspaces_swept", removed=removed)


def _described(name: str, note: str | None) -> Workspace:
    """Собирает копию из имени базы и её описания."""
    dataset = name.removeprefix(PREFIX).rsplit("__", 1)[0]
    created = datetime.min.replace(tzinfo=UTC)
    if note is not None and note.startswith(f"{MARK}|"):
        try:
            created = datetime.fromisoformat(note.split("|", 1)[1])
        except ValueError:  # pragma: no cover — чужая метка в описании
            created = datetime.min.replace(tzinfo=UTC)
    return Workspace(name=name, dataset=dataset, created_at=created)
