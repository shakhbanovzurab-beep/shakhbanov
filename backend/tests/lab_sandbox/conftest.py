"""Ядро песочницы: состояние сессии, вывод, пределы, остановка.

Здесь проверяется то, что делает сам агент, — процесс-ядро и разговор с ним.
Изоляция читателей друг от друга агентом не обеспечивается и потому здесь не
проверяется: её даёт контейнер, и её доказывают состязательные тесты против
развёрнутого стенда (`test_lab_adversarial.py`).
"""

import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from app.features.lab.sandbox.agent import Agent


@pytest.fixture
async def kernel(tmp_path: Path) -> AsyncIterator[Agent]:
    """Агент с настоящим процессом-ядром.

    Общий каталог читателя — временный: в песочнице его монтирует брокер, а
    здесь ядро запускается без контейнера, и писать ему некуда.
    """
    os.environ["LAB_SHARED_DIR"] = str(tmp_path)
    agent = Agent()
    try:
        yield agent
    finally:
        await agent.close()
