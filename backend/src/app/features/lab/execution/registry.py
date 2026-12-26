"""Исполнители, поднятые на этом стенде.

Набор собирается по настройкам один раз на процесс: у исполнителя SQL внутри
пулы соединений, и создавать его на каждый запрос значило бы платить
рукопожатием к базе за каждое нажатие «Выполнить».

Языку без настроенного исполнителя достаётся заглушка. Она не удаляется и
когда исполнители появятся: стенд без песочницы — законное состояние, и
отвечать на нём отказом правильнее, чем не отвечать вовсе.
"""

from collections.abc import Mapping

from app.core.config import settings
from app.core.logging import get_logger
from app.features.lab.execution.base import LabRunner, UnavailableLabRunner
from app.features.lab.execution.python import BrokerRunner
from app.features.lab.execution.sql import PostgresLabRunner
from app.features.lab.schemas import LabLanguage
from app.features.lab.workspaces import Workspaces

log = get_logger(__name__)

_RUNNERS: dict[LabLanguage, LabRunner] = {}


def _build() -> dict[LabLanguage, LabRunner]:
    """Собирает исполнителей по настройкам стенда."""
    unavailable = UnavailableLabRunner()
    built: dict[LabLanguage, LabRunner] = {
        "python": unavailable,
        "sql": unavailable,
        "pyspark": unavailable,
    }
    if settings.lab_postgres_dsn is not None:
        # Личные копии наборов подключаются только вместе: без роли-создателя
        # копию не завести, без роли записи в неё не написать. Одна из двух
        # без другой — это полработы, и стенд честнее оставить на чтении.
        keeper = settings.lab_keeper_dsn
        author = settings.lab_author_dsn
        workspaces = Workspaces(str(keeper)) if keeper is not None and author else None
        built["sql"] = PostgresLabRunner(
            str(settings.lab_postgres_dsn),
            str(author) if author is not None else None,
            workspaces,
        )
        log.info("lab_runner_ready", language="sql", workspaces=workspaces is not None)
    else:
        log.info("lab_runner_missing", language="sql")

    # Наличие сокета не проверяется на старте: брокер поднимается своим чередом
    # и может отстать от API. Клиент честно отвечает отказом, пока сокета нет,
    # и начинает работать, как только тот появится, — без перезапуска.
    if settings.lab_broker_socket:
        # Один исполнитель на два языка: путь до песочницы общий, различает их
        # брокер — по языку он выбирает образ и пределы. Общий объект здесь
        # означает и общий пул соединений к брокеру.
        broker = BrokerRunner(settings.lab_broker_socket)
        built["python"] = broker
        built["pyspark"] = broker
        log.info("lab_runner_ready", language="python", socket=settings.lab_broker_socket)
        log.info("lab_runner_ready", language="pyspark", socket=settings.lab_broker_socket)
    else:
        log.info("lab_runner_missing", language="python")
    return built


def runners() -> Mapping[LabLanguage, LabRunner]:
    """Исполнители процесса."""
    if not _RUNNERS:
        _RUNNERS.update(_build())
    return _RUNNERS


def workspaces() -> Workspaces | None:
    """Личные копии наборов этого стенда.

    Спрашивается у исполнителя SQL, а не собирается заново: копии заводит он,
    и второй объект с тем же знанием разошёлся бы с первым в первый же день.
    """
    sql = runners().get("sql")
    return sql.workspaces if isinstance(sql, PostgresLabRunner) else None


async def close_runners() -> None:
    """Закрывает пулы и гасит ядра при остановке приложения."""
    # Заглушка стоит сразу на нескольких языках — закрывать её трижды незачем.
    for runner in {id(item): item for item in _RUNNERS.values()}.values():
        await runner.close()
    _RUNNERS.clear()
