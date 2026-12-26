"""Брокер: объявленная изоляция.

Свойства, которые обеспечивает Docker — отсутствие сети, корень на чтение,
непривилегированный пользователь, — проверяются здесь по объявлению, а на
поведение их проверяет `test_lab_adversarial.py` против развёрнутого стенда.
"""

import inspect
from pathlib import Path
from typing import Final

import yaml

from app.features.lab.broker import recipe as recipe_module
from app.features.lab.broker import sandbox as sandbox_module
from app.features.lab.broker.installer import Installer

REPO_ROOT: Final = Path(__file__).resolve().parents[3]


def _service(name: str) -> dict[str, object]:
    compose = yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    service: dict[str, object] = compose["services"][name]
    return service


def test_broker_has_no_network() -> None:
    """У брокера сокет Docker, то есть root на хосте. Сети ему не нужно."""
    assert _service("lab-broker")["network_mode"] == "none"


def test_broker_is_the_only_holder_of_the_docker_socket() -> None:
    """Сокет Docker не должен появиться больше нигде: это root на хосте."""
    compose = yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    holders = [
        name
        for name, service in compose["services"].items()
        if any("docker.sock" in str(volume) for volume in service.get("volumes", []))
    ]
    assert holders == ["lab-broker"]


def test_mirror_network_has_no_way_out() -> None:
    """Сеть установщика внутренняя: маршрута наружу в ней нет."""
    compose = yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    assert compose["networks"]["lab-mirror"]["internal"] is True


def test_sandbox_is_created_without_network() -> None:
    """Главное свойство песочницы записано в описании её контейнера.

    Описание читается вместе с томами: точки монтирования вынесены в соседнюю
    функцию, и проверять их порознь значило бы проверять половину.
    """
    source = inspect.getsource(recipe_module.container_recipe) + inspect.getsource(
        recipe_module.volumes
    )

    assert '"network_mode": "none"' in source
    assert '"read_only": True' in source
    assert '"cap_drop": ["ALL"]' in source
    assert '"no-new-privileges:true"' in source
    assert '"pids_limit"' in source
    assert '"mem_limit"' in source
    assert '"nano_cpus"' in source
    # Пакеты приезжают только на чтение: писать в них песочница не должна.
    assert '"mode": "ro"' in source


def test_sandbox_paths_never_carry_user_input() -> None:
    """Путь строится только из выданного брокером идентификатора.

    Идентификатор сессии называет клиент; попади он в путь — обход каталогов
    открылся бы строкой вида `../../`.
    """
    start = inspect.getsource(sandbox_module.SandboxPark._start)
    recipe = inspect.getsource(recipe_module.container_recipe)

    assert "uuid.uuid4().hex" in start
    assert "RUN_ROOT / sandbox_id" in start
    assert "PACKAGES_ROOT / sandbox_id" in start
    for source in (start, recipe):
        assert "/ session" not in source
        assert "{session}" not in source


def test_installer_runs_as_the_broker_so_cleanup_can_follow() -> None:
    """Установщик пишет под пользователем брокера — иначе за ним не убрать.

    Файлы pip создаёт каталогами 0755 от своего uid; удаление файла требует
    записи в его каталог, и брокер под другим пользователем не может. Тома с
    пакетами оставались навсегда, а `ignore_errors` это скрывал.
    """
    source = inspect.getsource(Installer._run)
    assert "os.getuid()" in source


def test_installer_forbids_building_from_source() -> None:
    """Сборка из исходников — это выполнение setup.py произвольного автора."""
    from app.features.lab.broker.installer import Installer  # noqa: PLC0415

    source = inspect.getsource(Installer._run)
    assert '"--only-binary=:all:"' in source
    assert "shell" not in source
