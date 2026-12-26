"""Что брокер держит на диске помимо песочниц: общий каталог читателя и отметки.

Общий каталог живёт дольше песочниц — он на человека, а не на сессию.
Отметки об обращении переживают перезапуск брокера, которого не переживает
его память.
"""

import contextlib
import hashlib
from pathlib import Path
from typing import Final

from app.features.lab.broker.layout import CATALOG_FILE, ROOT

# Общий каталог читателя: один на человека, а не на песочницу. Так `lab.put`
# в ноутбуке Python и `lab.get` в ноутбуке PySpark говорят об одном и том же —
# это два разных контейнера одного читателя. Соседнему читателю каталог не
# монтируется, и пути к нему у него нет.
SHARED_ROOT: Final = ROOT / "shared"
# Отметки о последнем обращении к песочнице: по файлу на каждую.
TOUCH_ROOT: Final = ROOT / "touched"


def shared_dir(owner: str) -> Path:
    """Каталог общих результатов читателя.

    Имя каталога — отпечаток владельца, а не сам владелец. Владелец приходит
    из cookie и заголовков, то есть снаружи, и подставлять его в путь на диске
    значило бы отдать имя каталога тому, кто прислал запрос.
    """
    fingerprint = hashlib.sha256(owner.encode()).hexdigest()[:32]
    return SHARED_ROOT / fingerprint


def ensure_shared(owner: str) -> Path:
    """Создаёт общий каталог читателя, если его ещё нет.

    Права те же и по той же причине, что у остальных каталогов песочницы:
    сменить владельца брокер не может — capabilities у него сняты, — а
    достижим каталог ровно двумя путями, изнутри своих песочниц и у брокера.
    Липкий бит запрещает песочнице удалять чужие файлы: у читателя их две, и
    ошибка в одной не должна стирать результаты второй.
    """
    path = shared_dir(owner)
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0o1777)
    return path


def write_catalog(owner: str, catalog: str) -> None:
    """Кладёт каталог наборов в общий каталог читателя."""
    with contextlib.suppress(OSError):
        target = ensure_shared(owner) / CATALOG_FILE
        target.write_text(catalog, encoding="utf-8")
        target.chmod(0o644)


def touch(sandbox_id: str) -> None:
    """Отмечает обращение к песочнице на диске.

    Память брокера — плохая память: перезапуск обнуляет её, и каждая живая
    песочница получала после него полный срок простоя заново. На стенде это
    значило, что забытые вкладки держат место часами, а сборщик их не видит.

    Файл переживает перезапуск, стоит одну запись метаданных и убирается
    вместе с самой песочницей.
    """
    with contextlib.suppress(OSError):
        TOUCH_ROOT.mkdir(parents=True, exist_ok=True)
        (TOUCH_ROOT / sandbox_id).touch()


def touched_at(sandbox_id: str) -> float | None:
    """Когда к песочнице обращались в последний раз, по данным диска."""
    try:
        return (TOUCH_ROOT / sandbox_id).stat().st_mtime
    except OSError:
        return None


def forget_touch(sandbox_id: str) -> None:
    """Убирает отметку вместе с песочницей."""
    with contextlib.suppress(OSError):
        (TOUCH_ROOT / sandbox_id).unlink()
