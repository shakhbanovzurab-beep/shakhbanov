"""Точка входа воркера: задачи зарегистрированы и модели разрешаются.

Фоновые задачи отказывали молча. Планировщик исправно ставил их в очередь,
воркер исправно её разбирал, а каждая задача, коснувшаяся базы, падала на
`User.refresh_tokens`: связи SQLAlchemy объявлены строками и разрешаются по
классам, зарегистрированным к первому запросу, а `app/worker.py` тянул только
модели самих задач. Отметку об успехе ставит успешное завершение — его не
было, и `/health/ready` сутками показывал «never» по задачам, которые никто не
чинил, потому что причина не попадала ни в один тест.

Проверки идут в отдельном процессе, и это здесь главное. В общем прогоне
`conftest` импортирует реестр моделей раньше любого теста, задачи регистрирует
на том же брокере, и точка входа выглядит исправной, чем бы она ни была.
Единственный честный способ проверить `app/worker.py` — запустить ровно то,
что запускает `taskiq`: пустой интерпретатор и один импорт.
"""

import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "src"

# Реестр моделей: `configure_mappers` разрешает все строковые ссылки в связях
# разом — то самое, что делает первый запрос к базе.
MAPPERS = """
import app.worker
from sqlalchemy.orm import configure_mappers

configure_mappers()
print("ok")
"""

# Расписание: задача, у которой оно объявлено, обязана быть видна брокеру
# воркера. Список задач в точке входа набран руками, и забытый импорт означает
# задачу, которую ставят в очередь и некому выполнить.
SCHEDULE = """
import pkgutil
from importlib import import_module

import app.features
import app.worker

scheduled = set()
for module in pkgutil.walk_packages(app.features.__path__, "app.features."):
    if not module.name.endswith(".jobs"):
        continue
    for value in vars(import_module(module.name)).values():
        labels = getattr(value, "labels", None)
        name = getattr(value, "task_name", None)
        if isinstance(labels, dict) and labels.get("schedule") and isinstance(name, str):
            scheduled.add(name)

assert scheduled, "ни одной задачи по расписанию не найдено — сломан сам поиск"
missing = scheduled - set(app.worker.broker.get_all_tasks())
assert not missing, f"у брокера воркера нет задач: {sorted(missing)}"
print("ok")
"""


def run_in_fresh_process(script: str) -> subprocess.CompletedProcess[str]:
    """Выполняет проверку в интерпретаторе, ничего о тестах не знающем."""
    return subprocess.run(  # noqa: S603 — исполняется собственный текст, не ввод
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(SOURCE)},
    )


def test_worker_resolves_every_orm_relationship() -> None:
    """Импорт точки входа делает реестр моделей полным."""
    result = run_in_fresh_process(MAPPERS)

    assert result.returncode == 0, result.stderr[-600:]


def test_every_scheduled_task_is_registered() -> None:
    """Задача с расписанием видна брокеру воркера."""
    result = run_in_fresh_process(SCHEDULE)

    assert result.returncode == 0, result.stderr[-600:]
