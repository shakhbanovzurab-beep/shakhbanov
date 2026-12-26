"""Брокер: разновидности песочниц, смена образа и общий каталог читателя."""

import time
from pathlib import Path

import pytest

from app.features.lab.broker import disk as disk_module
from app.features.lab.broker import recipe as recipe_module
from app.features.lab.broker.broker import Broker
from app.features.lab.broker.layout import LABEL_FLAVOR
from app.features.lab.broker.sandbox import Sandbox


def test_pyspark_gets_its_own_image_and_budget() -> None:
    """У песочницы с JVM другой образ и другие пределы — но та же изоляция."""
    plain = recipe_module.container_recipe("a" * 32, "s", "o", 20000, 0.0, "python")
    spark = recipe_module.container_recipe("b" * 32, "s", "o", 20000, 0.0, "pyspark")

    assert plain["image"] != spark["image"]
    assert spark["mem_limit"] != plain["mem_limit"]
    assert spark["pids_limit"] > plain["pids_limit"]
    # Изоляция от разновидности не зависит: она задаётся одинаково.
    for recipe in (plain, spark):
        assert recipe["network_mode"] == "none"
        assert recipe["read_only"] is True
        assert recipe["cap_drop"] == ["ALL"]
        assert recipe["user"] == "20000:20000"


def test_flavor_is_written_on_the_container() -> None:
    """Разновидность читается с метки: реестр — Docker, а не память брокера."""
    recipe = recipe_module.container_recipe("c" * 32, "s", "o", 20001, 0.0, "pyspark")

    assert recipe["labels"][LABEL_FLAVOR] == "pyspark"


def test_flavor_comes_from_the_language_not_the_client() -> None:
    assert recipe_module.flavor_of("pyspark") == "pyspark"
    assert recipe_module.flavor_of("python") == "python"
    # Что угодно неизвестное — обычная песочница, а не отказ и не подстановка.
    assert recipe_module.flavor_of("../../etc/passwd") == "python"


def test_idle_mark_survives_a_broker_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Отметка о последнем обращении живёт на диске, а не только в памяти.

    Память брокера обнуляется перезапуском, и без диска каждая живая песочница
    получала бы полный срок простоя заново — то есть забытые вкладки держали
    бы место часами.
    """
    monkeypatch.setattr(disk_module, "TOUCH_ROOT", tmp_path / "touched")

    assert disk_module.touched_at("s1") is None
    disk_module.touch("s1")
    assert disk_module.touched_at("s1") is not None

    disk_module.forget_touch("s1")
    assert disk_module.touched_at("s1") is None


class _Park:
    """Парк из одной песочницы: проверяется решение брокера, а не Docker."""

    def __init__(self, sandbox: Sandbox, image: str) -> None:
        self._sandbox: Sandbox | None = sandbox
        self._image = image
        self.destroyed: list[str] = []

    async def alive(self) -> list[Sandbox]:
        """Живые песочницы."""
        return [] if self._sandbox is None else [self._sandbox]

    async def current_image(self, flavor: str) -> str:
        """Образ, из которого поднимаются песочницы сейчас."""
        del flavor
        return self._image

    async def destroy(self, sandbox: Sandbox) -> None:
        """Гасит песочницу."""
        self.destroyed.append(sandbox.id)
        self._sandbox = None

    async def orphans(self) -> int:
        """Сирот нет."""
        return 0

    async def sweep_shared(self, owners: set[str]) -> int:
        """Общих каталогов в этом парке нет."""
        del owners
        return 0


def _broker(park: _Park, *, busy: bool) -> Broker:
    """Брокер с подменённым парком и заранее известной занятостью."""
    broker = Broker()
    broker.park = park  # type: ignore[assignment]

    async def occupied(sandbox: Sandbox) -> bool:
        del sandbox
        return busy

    broker._busy = occupied  # type: ignore[method-assign]
    return broker


def _sandbox(image: str) -> Sandbox:
    """Живая песочница, поднятая из указанного образа."""
    return Sandbox(
        id="s1",
        key="0123456789abcdef:python",
        owner="reader",
        uid=20_001,
        born=time.time(),
        container="c1",
        image=image,
    )


async def test_sandbox_from_a_previous_image_is_retired() -> None:
    """Иначе исправленное ядро не доезжает до читателя часами.

    Контейнер выбирает образ при рождении и живёт с ним до конца сессии.
    Выкатив правку учебного ядра, стенд продолжал отвечать прежним — и
    отличить «не починили» от «не доехало» читатель не мог никак.
    """
    park = _Park(_sandbox("sha256:старый"), "sha256:новый")

    assert await _broker(park, busy=False).reap() == 1
    assert park.destroyed == ["s1"]


async def test_counting_cell_is_not_interrupted_by_a_new_image() -> None:
    """Вывод пропал бы на середине, а ячейка досчитается и без нас."""
    park = _Park(_sandbox("sha256:старый"), "sha256:новый")

    assert await _broker(park, busy=True).reap() == 0
    assert park.destroyed == []


async def test_unknown_image_retires_nobody() -> None:
    """Образа с таким именем нет — судить не по чему, и гасить не за что."""
    park = _Park(_sandbox("sha256:старый"), "")

    assert await _broker(park, busy=False).reap() == 0
    assert park.destroyed == []


def test_shared_directory_is_per_reader_not_per_session() -> None:
    """Ноутбук Python и ноутбук PySpark — разные песочницы одного читателя.

    Результат, положенный в одной, обязан читаться в другой: иначе обмен между
    языками не работает вовсе. Поэтому каталог называется по читателю.
    """
    python_notebook = disk_module.shared_dir("a:читатель")
    spark_notebook = disk_module.shared_dir("a:читатель")

    assert python_notebook == spark_notebook


def test_shared_directory_of_another_reader_is_a_different_place() -> None:
    """Соседу каталог не монтируется, и путь к нему у него другой."""
    mine = disk_module.shared_dir("a:первый")
    theirs = disk_module.shared_dir("a:второй")

    assert mine != theirs


def test_shared_directory_never_carries_the_owner_verbatim() -> None:
    """Владелец приходит снаружи — из cookie и заголовков.

    Подставить его в путь значило бы отдать имя каталога на диске тому, кто
    прислал запрос.
    """
    path = disk_module.shared_dir("a:../../etc/passwd")

    assert "passwd" not in str(path)
    assert ".." not in str(path)
    assert path.parent == disk_module.SHARED_ROOT
