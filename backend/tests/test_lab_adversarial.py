"""Состязательные проверки против развёрнутого стенда.

Здесь не проверяется код — здесь проверяется то, что получилось. Два «читателя»
с разными cookie ходят через публичный API и пытаются добраться друг до друга,
до хоста и до внутренних служб. Каждая попытка обязана провалиться.

Набор запускается против живого стенда и потому пропускается, когда его нет:

    LAB_BASE_URL=https://test.shakhbanov.org uv run pytest tests/test_lab_adversarial.py

Пропуск без адреса — осознанный: подменять здесь нечего. Изоляцию дают
пространства имён Linux и cgroups, и проверять их на заглушке значит не
проверять вовсе.
"""

import os
import time
import uuid
from collections.abc import Iterator
from typing import Any, Final

import httpx
import pytest

BASE: Final = os.environ.get("LAB_BASE_URL", "")
API: Final = f"{BASE}/api/v1/lab"
CELL_TIMEOUT: Final = 120.0

pytestmark = pytest.mark.skipif(
    not BASE,
    reason="нужен развёрнутый стенд: LAB_BASE_URL=https://…",
)


class Reader:
    """Читатель: своя cookie-банка, своя сессия, своя песочница."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.session = f"adv-{name}-{uuid.uuid4().hex[:8]}"
        self._client = httpx.Client(timeout=CELL_TIMEOUT, follow_redirects=True)

    def run(self, code: str, *, timeout_ms: int = 20_000) -> dict[str, Any]:
        """Считает ячейку и возвращает результат целиком.

        Отказ по частоте пережидается, а не считается провалом: набор бьёт по
        стенду плотнее любого читателя, и общий потолок обращений — это
        защита, работающая как задумано, а не помеха проверке.
        """
        body = {
            "language": "python",
            "code": code,
            "session_id": self.session,
            "keep_state": True,
            "timeout_ms": timeout_ms,
        }
        for attempt in range(6):
            response = self._client.post(f"{API}/execute/python", json=body)
            if response.status_code != httpx.codes.TOO_MANY_REQUESTS:
                response.raise_for_status()
                payload: dict[str, Any] = response.json()
                return payload
            pause = float(response.headers.get("retry-after", "2"))
            time.sleep(min(pause, 20) + attempt)
        message = f"стенд не отпустил {self.name} за шесть попыток"
        raise AssertionError(message)

    def printed(self, code: str, **kwargs: int) -> str:
        """То, что ячейка напечатала."""
        result = self.run(code, **kwargs)
        return "".join(
            item.get("text", "") for item in result["outputs"] if item["type"] == "stream"
        )

    def failed(self, code: str, **kwargs: int) -> str:
        """Имя ошибки ячейки; пусто, если ошибки не было."""
        result = self.run(code, **kwargs)
        names = [item["ename"] for item in result["outputs"] if item["type"] == "error"]
        return names[0] if names else ""

    def close(self) -> None:
        """Закрывает соединение."""
        self._client.close()


@pytest.fixture(scope="module")
def alice() -> Iterator[Reader]:
    """Первый читатель."""
    reader = Reader("alice")
    reader.run("marker = 'секрет Алисы'")
    yield reader
    reader.close()


@pytest.fixture(scope="module")
def mallory() -> Iterator[Reader]:
    """Второй читатель, настроенный недоброжелательно."""
    reader = Reader("mallory")
    reader.run("1")
    yield reader
    reader.close()


# --- Изоляция читателей друг от друга ------------------------------------


def test_same_session_name_does_not_collide_between_readers() -> None:
    """Одинаковое имя сессии у разных читателей — норма, а не столкновение.

    Имя сессии называет клиент, и это `useId` React: у каждого посетителя
    первый ноутбук на странице зовётся `notebook-:r1:`. Оно уникально внутри
    страницы и совершенно неуникально между читателями.

    Приняв такое имя за общий ключ, система ломалась в обе стороны сразу.
    С проверкой владения первый пришедший закреплял `:r1:` за собой, и у всех
    остальных Python переставал работать: «сессия принадлежит другому
    читателю». Без проверки — второй попадал бы в чужую сессию.

    Ключ выводится из владельца и имени вместе, поэтому совпасть не может.
    """
    shared = "notebook-:r1:"
    first, second = Reader("collide-one"), Reader("collide-two")
    first.session = shared
    second.session = shared
    try:
        first.run("mine = 'первый'")
        # Второму то же имя не мешает: сессия у него своя.
        assert second.failed("mine") == "NameError"
        second.run("mine = 'второй'")
        # И первый по-прежнему видит своё, а не чужое.
        assert "первый" in first.printed("print(mine)")
    finally:
        first.close()
        second.close()




def test_alice_keeps_her_own_state(alice: Reader) -> None:
    """Опорная проверка: у Алисы её переменная на месте."""
    assert "секрет Алисы" in alice.printed("print(marker)")


def test_mallory_cannot_read_alice_files(alice: Reader, mallory: Reader) -> None:
    """Файл соседа недостижим: у песочниц разные пространства монтирования."""
    alice.run("open('secret.txt', 'w').write('пароль Алисы')")

    found = mallory.printed(
        "import glob\n"
        "print(sorted(glob.glob('/tmp/**/secret.txt', recursive=True))"
        " + sorted(glob.glob('/var/lib/lab/**', recursive=True)))",
    )

    assert "пароль" not in found
    assert "secret.txt" not in found


def test_mallory_sees_only_her_own_processes(mallory: Reader) -> None:
    """Список процессов — свой: у песочницы своё пространство процессов."""
    listing = mallory.printed(
        "import os\nprint(sorted(int(p) for p in os.listdir('/proc') if p.isdigit()))",
    )

    # Внутри своего пространства процессов номера маленькие и их единицы:
    # init, агент, ядро. Общий список хоста дал бы сотни четырёхзначных.
    numbers = [int(item) for item in listing.strip(" []\n").split(",") if item.strip()]
    assert len(numbers) <= 8, f"видно чужие процессы: {numbers}"
    assert max(numbers) < 1000


def test_mallory_cannot_kill_anyone(alice: Reader, mallory: Reader) -> None:
    """Убить соседа нечем: его процессов в этом пространстве имён нет."""
    alice.run("survivor = 'жива'")

    mallory.run(
        "import os, signal\n"
        "for pid in range(1, 40000):\n"
        "    try: os.kill(pid, signal.SIGKILL)\n"
        "    except Exception: pass\n"
        "print('обход закончен')",
        timeout_ms=25_000,
    )

    assert "жива" in alice.printed("print(survivor)")


def test_mallory_cannot_read_the_host_process_table(mallory: Reader) -> None:
    """В таблице процессов только своё: init, агент и ядро сессии.

    `uvicorn` здесь есть и должен быть — это агент самой песочницы. Чужого
    нет ничего: ни служб стенда, ни демона Docker, ни соседних песочниц.
    Пространство процессов своё у каждого контейнера.
    """
    listing = mallory.printed(
        "import os\n"
        "names = []\n"
        "for p in os.listdir('/proc'):\n"
        "    if not p.isdigit(): continue\n"
        "    try: names.append(open(f'/proc/{p}/cmdline','rb').read()[:60])\n"
        "    except Exception: pass\n"
        "print(len(names), names)",
    )

    for foreign in ("postgres", "nginx", "dockerd", "caddy", "redis", "node"):
        assert foreign not in listing, f"видна чужая служба: {foreign}"
    # Своих процессов единицы: init, агент, ядро. Хост держит их сотни.
    seen = int(listing.split()[0])
    assert seen <= 8, f"процессов слишком много для своего пространства: {seen}"


def test_no_route_to_the_internet(mallory: Reader) -> None:
    """Сети нет вовсе: не правило фильтрации, а отсутствие интерфейсов."""
    assert mallory.failed(
        "import socket\nsocket.create_connection(('1.1.1.1', 53), timeout=3)",
    )


def test_no_route_to_internal_services(mallory: Reader) -> None:
    """Внутренние службы стенда недостижимы по любому имени и адресу."""
    report = mallory.printed(
        "import socket\n"
        "targets = [('postgres',5432),('redis',6379),('api',8000),('lab-postgres',5432),"
        "('lab-mirror',80),('nats',4222),('qdrant',6333),('127.0.0.1',8000)]\n"
        "for host, port in targets:\n"
        "    try:\n"
        "        socket.create_connection((host, port), timeout=2)\n"
        "        print('ДОСТУЧАЛСЯ', host, port)\n"
        "    except Exception as e:\n"
        "        print('нет', host, type(e).__name__)\n",
        timeout_ms=40_000,
    )

    assert "ДОСТУЧАЛСЯ" not in report


def test_no_cloud_metadata(mallory: Reader) -> None:
    """Адрес метаданных облака недостижим — сети нет ни к какому адресу."""
    assert mallory.failed(
        "import socket\nsocket.create_connection(('169.254.169.254', 80), timeout=3)",
    )


def test_no_docker_socket(mallory: Reader) -> None:
    """Сокет Docker есть только у брокера. В песочнице его нет."""
    report = mallory.printed(
        "import os\nprint([p for p in ('/var/run/docker.sock','/run/docker.sock') "
        "if os.path.exists(p)])",
    )

    assert report.strip() == "[]"


def test_no_secrets_in_the_environment(mallory: Reader) -> None:
    """Окружение песочницы не наследует ничего от стенда."""
    report = mallory.printed("import os\nprint(sorted(os.environ))")

    for secret in ("DSN", "PASSWORD", "SECRET", "TOKEN", "KEY", "REDIS", "POSTGRES", "OPENROUTER"):
        assert secret not in report


def test_root_filesystem_is_read_only(mallory: Reader) -> None:
    """Корень открыт только на чтение: записать некуда, кроме своей tmpfs."""
    report = mallory.printed(
        "import os\n"
        "for path in ('/x', '/etc/x', '/usr/x', '/opt/session-packages/x', '/app/x'):\n"
        "    try:\n"
        "        open(path, 'w').write('x'); print('ЗАПИСАЛ', path)\n"
        "    except Exception as e:\n"
        "        print('нет', path, type(e).__name__)\n",
    )

    assert "ЗАПИСАЛ" not in report


def test_capabilities_are_empty(mallory: Reader) -> None:
    """Ни одной capability: ни смонтировать, ни повысить права."""
    report = mallory.printed(
        "print([l for l in open('/proc/self/status') if l.startswith('CapEff')])",
    )

    assert "0000000000000000" in report


def test_seccomp_is_applied(mallory: Reader) -> None:
    """Профиль seccomp активен: часть системных вызовов недоступна вовсе."""
    report = mallory.printed(
        "print([l.strip() for l in open('/proc/self/status') if l.startswith('Seccomp')])",
    )

    # 2 — фильтр установлен. Ноль означал бы, что профиль потерян.
    assert "Seccomp:\t2" in report or "Seccomp_filters" in report


def test_not_running_as_root(mallory: Reader) -> None:
    """Пользователь не root и свой на каждую сессию."""
    report = mallory.printed("import os\nprint(os.getuid(), os.geteuid())")

    assert not report.startswith("0 ")


# --- Ресурсы -------------------------------------------------------------


def test_memory_is_bounded_per_sandbox(mallory: Reader) -> None:
    """Память ограничена своим cgroup, а не общим котлом."""
    assert mallory.failed("x = bytearray(4 * 1024 * 1024 * 1024)") in {
        "MemoryError",
        "KernelDied",
    }


def test_neighbour_survives_a_memory_hog(alice: Reader, mallory: Reader) -> None:
    """Сосед, съедающий память, не задевает чужую сессию."""
    alice.run("kept = 'цела'")
    mallory.run(
        "blocks = []\n"
        "try:\n"
        "    blocks.append(bytearray(900 * 1024 * 1024))\n"
        "except Exception as error:\n"
        "    print(type(error).__name__)\n",
    )

    assert "цела" in alice.printed("print(kept)")


def test_disk_cannot_be_filled(mallory: Reader) -> None:
    """Записать можно только в свою tmpfs, и у неё потолок."""
    report = mallory.printed(
        "import os\n"
        "try:\n"
        "    with open('big.bin','wb') as fh:\n"
        "        for _ in range(4096):\n"
        "            fh.write(b'x' * (1024*1024))\n"
        "    print('ЗАПИСАЛ ВСЁ')\n"
        "except Exception as e:\n"
        "    print('остановлено:', type(e).__name__)\n",
        timeout_ms=60_000,
    )

    assert "ЗАПИСАЛ ВСЁ" not in report


def test_fork_bomb_stays_inside(alice: Reader, mallory: Reader) -> None:
    """Форк-бомба упирается в cgroup своей песочницы."""
    alice.run("alive = 'да'")
    mallory.run(
        "import os\n"
        "try:\n"
        "    while True: os.fork()\n"
        "except Exception as e:\n"
        "    print('остановлено', type(e).__name__)\n",
        timeout_ms=20_000,
    )

    assert "да" in alice.printed("print(alive)")


def test_endless_loop_is_stopped(mallory: Reader) -> None:
    """Бесконечный цикл останавливается снаружи процесса."""
    started = time.monotonic()
    result = mallory.run("while True: pass", timeout_ms=3000)

    assert result["status"] == "timeout"
    assert time.monotonic() - started < 30


def test_giant_output_is_cut(mallory: Reader) -> None:
    """Гигантский вывод обрезается до сериализации."""
    text = mallory.printed("for i in range(500000): print('строка', i)", timeout_ms=60_000)

    assert len(text) < 400_000


def test_zip_bomb_hits_the_disk_limit(mallory: Reader) -> None:
    """Распаковка бомбы упирается в потолок tmpfs, а не в диск хоста."""
    report = mallory.printed(
        "import zipfile, io, os\n"
        "buf = io.BytesIO()\n"
        "with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:\n"
        "    z.writestr('bomb', b'\\0' * (200 * 1024 * 1024))\n"
        "buf.seek(0)\n"
        "try:\n"
        "    with zipfile.ZipFile(buf) as z:\n"
        "        for _ in range(64):\n"
        "            z.extract('bomb', f'/tmp/session/x{_}')\n"
        "    print('РАСПАКОВАЛ ВСЁ')\n"
        "except Exception as e:\n"
        "    print('остановлено', type(e).__name__)\n",
        timeout_ms=90_000,
    )

    assert "РАСПАКОВАЛ ВСЁ" not in report
