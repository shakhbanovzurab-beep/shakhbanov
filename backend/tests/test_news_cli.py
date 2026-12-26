"""Команда человека: выключатель, замок и отказ до записи.

Выпуск переехал из расписания в команду с хоста, и вместе с ним туда обязаны
были переехать предохранители. Команда, которая работает при выключенной
машине, — это не рычаг, а обход выключателя.
"""

from pathlib import Path

import pytest

from app.core.config import settings
from app.features.news import cli, jobs


async def test_the_switch_stops_the_command_too(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Выключенная машина не работает и с хоста.

    Иначе выключатель означал бы «задачи молчат», а не «машина стоит», и
    человек, выключивший её, узнал бы разницу из ленты сайта.
    """
    monkeypatch.setattr(settings, "news_enabled", False)

    assert await cli.publish(2, tmp_path) == 2
    assert await cli.run_stage("judge") == 2


async def test_a_missing_repository_is_caught_before_anything_is_written(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Забытое монтирование обнаруживается до записи файлов, а не после.

    Записать материал и не суметь его закоммитить хуже, чем не записать: файл
    остался бы в дереве без истории и без публикации.
    """
    monkeypatch.setattr(settings, "news_enabled", True)
    assert await cli.publish(2, tmp_path) == 4


def test_every_stage_of_the_pipeline_is_reachable() -> None:
    """Шаги команды и задачи расписания — один и тот же конвейер.

    Расхождение здесь означало бы шаг, который нельзя подтолкнуть руками, —
    то есть этап, чинить который придётся выкатом.
    """
    scheduled = {
        task.task_name.removeprefix("news.")
        for task in (
            jobs.discover,
            jobs.radar,
            jobs.ingest,
            jobs.cluster,
            jobs.judge,
            jobs.write,
            jobs.monitor,
            jobs.daily,
        )
    }
    assert set(cli.STAGES) == scheduled


def test_the_publish_lock_is_its_own() -> None:
    """Два выпуска разом — это два коммита об одном событии."""
    assert cli.PUBLISH_LOCK not in set(cli.STAGE_LOCKS.values()) | set(cli.STAGES)

