"""Метрики учебной среды.

Собраны в одном месте и в общий реестр приложения: `/metrics` у API уже
закрыт токеном и уже собирается Prometheus, и заводить второй сборщик ради
песочниц незачем.

Что мерить, выбрано по тому, чем деградация проявляется у читателя. Число
песочниц и глубина очереди показывают, упрётся ли следующий в отказ. Время
подъёма отделено от времени счёта: первое — плата за холодную сессию, второе
— то, за чем читатель пришёл, и смешивать их в одной гистограмме значит не
увидеть ни того, ни другого. Отказы разложены по причине: «занято» и «умерло»
требуют разных действий.
"""

import asyncio
from typing import Final

from prometheus_client import Counter, Gauge, Histogram

from app.core.metrics import registry

# Границы под цели: тёплая ячейка укладывается в сотни миллисекунд, холодный
# подъём — в единицы секунд, а всё, что дольше тридцати, упирается в таймаут.
_RUN_BUCKETS: Final = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 20.0, 30.0, 60.0)
_START_BUCKETS: Final = (0.5, 1.0, 2.0, 3.0, 5.0, 8.0, 15.0, 30.0)

# Как часто снимается состояние парка. Чаще незачем: Prometheus всё равно
# собирает раз в пятнадцать секунд, а каждый обход опрашивает Docker.
WATCH_INTERVAL_SECONDS: Final = 15

executions_total: Final = Counter(
    "shk_lab_executions_total",
    "Запуски кода в учебной среде",
    labelnames=("language", "status"),
    registry=registry,
)
execution_seconds: Final = Histogram(
    "shk_lab_execution_seconds",
    "Время выполнения ячейки, как его ждал читатель",
    labelnames=("language",),
    buckets=_RUN_BUCKETS,
    registry=registry,
)
refusals_total: Final = Counter(
    "shk_lab_refusals_total",
    "Отказы: занятость, квоты, чужая сессия",
    labelnames=("reason",),
    registry=registry,
)
cpu_seconds_total: Final = Counter(
    "shk_lab_cpu_seconds_total",
    "Списанные процессорные секунды",
    registry=registry,
)
install_bytes_total: Final = Counter(
    "shk_lab_install_bytes_total",
    "Байты, записанные при установке пакетов",
    registry=registry,
)

sandboxes_active: Final = Gauge(
    "shk_lab_sandboxes_active",
    "Живые песочницы",
    registry=registry,
)
sandboxes_capacity: Final = Gauge(
    "shk_lab_sandboxes_capacity",
    "Потолок числа песочниц",
    registry=registry,
)
queue_waiting: Final = Gauge(
    "shk_lab_queue_waiting",
    "Запросов ждёт места в очереди на исполнение",
    registry=registry,
)
sandbox_memory_bytes: Final = Gauge(
    "shk_lab_sandbox_memory_bytes",
    "Память песочниц: сумма и наибольшая",
    labelnames=("kind",),
    registry=registry,
)
sandbox_age_seconds: Final = Gauge(
    "shk_lab_sandbox_age_seconds",
    "Возраст самой старой живой песочницы",
    registry=registry,
)
reaped_total: Final = Counter(
    "shk_lab_reaped_total",
    "Убранные песочницы по причине уборки",
    labelnames=("reason",),
    registry=registry,
)
broker_failures_total: Final = Counter(
    "shk_lab_broker_failures_total",
    "Сбои разговора с брокером",
    labelnames=("kind",),
    registry=registry,
)


def observe_execution(language: str, status: str, seconds: float) -> None:
    """Записывает завершённый запуск."""
    executions_total.labels(language=language, status=status).inc()
    execution_seconds.labels(language=language).observe(seconds)


def observe_refusal(reason: str) -> None:
    """Записывает отказ до исполнения: квота, занятость, чужая сессия."""
    refusals_total.labels(reason=reason).inc()


def observe_cpu(seconds: float) -> None:
    """Записывает списанные процессорные секунды."""
    cpu_seconds_total.inc(max(seconds, 0.0))


def observe_install(size: int) -> None:
    """Записывает объём установленных пакетов."""
    install_bytes_total.inc(max(size, 0))


def observe_broker_failure(kind: str) -> None:
    """Записывает сбой разговора с брокером."""
    broker_failures_total.labels(kind=kind).inc()


def set_park(
    *,
    active: int,
    capacity: int,
    waiting: int,
    memory_sum: float,
    memory_max: float,
    oldest_age: float,
) -> None:
    """Обновляет снимок парка песочниц."""
    sandboxes_active.set(active)
    sandboxes_capacity.set(capacity)
    queue_waiting.set(waiting)
    sandbox_memory_bytes.labels(kind="sum").set(memory_sum)
    sandbox_memory_bytes.labels(kind="max").set(memory_max)
    sandbox_age_seconds.set(oldest_age)


async def watch() -> None:
    """Снимает состояние парка песочниц в метрики.

    Опрашивает брокер, а не считает по своим ответам: реплик API несколько, и
    каждая знает только свои запросы, тогда как песочницы общие. Числа берутся
    у cgroup через брокер — изнутри песочницы их подделать нельзя.

    Живёт весь срок процесса и переживает любые ошибки: метрики не должны
    ронять приложение, а замолчавший сборщик виден по застывшим значениям.
    """
    from app.features.lab.execution import registry as runners  # noqa: PLC0415
    from app.features.lab.execution.python import BrokerRunner  # noqa: PLC0415

    while True:
        await asyncio.sleep(WATCH_INTERVAL_SECONDS)
        runner = runners.runners().get("python")
        if not isinstance(runner, BrokerRunner):
            continue
        try:
            park = await runner.park()
        except Exception as error:  # noqa: BLE001 — метрики не роняют приложение
            observe_broker_failure(type(error).__name__)
            continue
        set_park(
            active=park.active,
            capacity=park.capacity,
            waiting=park.waiting,
            memory_sum=sum(park.memory),
            memory_max=max(park.memory, default=0.0),
            oldest_age=max(park.ages, default=0.0),
        )
