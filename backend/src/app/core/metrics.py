"""Метрики Prometheus.

До этого модуля метрик не было ни одной. `excluded_urls="/health,/metrics"` в
настройке трассировки перечислял адрес `/metrics`, которого не существовало.
Следствие проверялось на живом стенде: диск на 97%, 79% комментариев застряли
в премодерации, семантический индекс ни разу не собирался, а рекомендатель ни
разу не обучался — и ни одно из этих состояний не было видно, потому что
`/health` отвечал двухсоткой.

Наружу метрики не проксируются: в конфигурации Caddy перечислены только
машинные форматы и `/api/*`, поэтому `/metrics` снаружи упирается в 404
фронтенда. Токен всё равно проверяется, когда задан, — внутренняя сеть не
аутентификация.
"""

from typing import Final

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest
from prometheus_client.openmetrics.exposition import CONTENT_TYPE_LATEST

from app.core.config import settings

registry: Final = CollectorRegistry(auto_describe=True)

# Раскладка по времени ответа. Границы выбраны под цели из бюджета
# производительности: 300 мс — потолок p99 для API, дальше идут корзины для
# хвоста, по которому видно деградацию.
_LATENCY_BUCKETS: Final = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.3, 0.5, 1.0, 2.5, 5.0, 10.0)

requests_total: Final = Counter(
    "shk_http_requests_total",
    "Обработанные HTTP-запросы",
    labelnames=("method", "route", "status"),
    registry=registry,
)
request_duration_seconds: Final = Histogram(
    "shk_http_request_duration_seconds",
    "Время обработки HTTP-запроса",
    labelnames=("method", "route"),
    buckets=_LATENCY_BUCKETS,
    registry=registry,
)
db_pool_connections: Final = Gauge(
    "shk_db_pool_connections",
    "Соединения пула SQLAlchemy",
    labelnames=("state",),
    registry=registry,
)
task_queue_depth: Final = Gauge(
    "shk_task_queue_depth",
    "Длина очереди фоновых задач",
    registry=registry,
)
job_last_success_timestamp: Final = Gauge(
    "shk_job_last_success_timestamp_seconds",
    "Время последнего успешного выполнения фоновой задачи",
    labelnames=("job",),
    registry=registry,
)
job_runs_total: Final = Counter(
    "shk_job_runs_total",
    "Запуски фоновых задач",
    labelnames=("job", "outcome"),
    registry=registry,
)
moderation_verdicts_total: Final = Counter(
    "shk_moderation_verdicts_total",
    "Вердикты гардрейла пользовательского контента",
    labelnames=("outcome",),
    registry=registry,
)
llm_tokens_total: Final = Counter(
    "shk_llm_tokens_total",
    "Израсходованные токены модели",
    labelnames=("model", "kind"),
    registry=registry,
)
llm_cost_usd_total: Final = Counter(
    "shk_llm_cost_usd_total",
    "Расход на модель в долларах",
    labelnames=("model",),
    registry=registry,
)
leo_turns_total: Final = Counter(
    "leo_turns_total",
    "Обращения к агенту по исходу: дошёл до ответа или остановился по пределу",
    ("outcome",),
    registry=registry,
)

leo_steps: Final = Histogram(
    "leo_steps",
    "Ходов модели на одно обращение",
    buckets=(1, 2, 3, 5, 8, 13, 21),
    registry=registry,
)

leo_debug_rounds: Final = Histogram(
    "leo_debug_rounds",
    "Итераций дебага на одно обращение",
    buckets=(0, 1, 2, 3, 5, 8),
    registry=registry,
)

leo_node_seconds: Final = Histogram(
    "leo_node_seconds",
    "Длительность узла графа",
    ("node",),
    buckets=(0.01, 0.05, 0.25, 1.0, 5.0, 20.0),
    registry=registry,
)

leo_tool_calls_total: Final = Counter(
    "leo_tool_calls_total",
    "Вызовы инструментов агента по исходу",
    ("tool", "ok"),
    registry=registry,
)

leo_turn_cost_usd: Final = Histogram(
    "leo_turn_cost_usd",
    "Стоимость одного обращения к агенту",
    buckets=(0.001, 0.005, 0.02, 0.05, 0.2, 0.5),
    registry=registry,
)

rate_limited_total: Final = Counter(
    "shk_rate_limited_total",
    "Отклонённые превышением частоты обращения",
    labelnames=("scope",),
    registry=registry,
)
search_degraded_total: Final = Counter(
    "shk_search_degraded_total",
    "Просадки слоёв поиска",
    labelnames=("layer",),
    registry=registry,
)
indexnow_urls_total: Final = Counter(
    "shk_indexnow_urls_total",
    "Адреса IndexNow по исходу: отправлены, отложены сверкой, отказ порога",
    labelnames=("outcome",),
    registry=registry,
)


def observe_request(method: str, route: str, status: int, seconds: float) -> None:
    """Записывает завершённый запрос."""
    requests_total.labels(method=method, route=route, status=str(status)).inc()
    request_duration_seconds.labels(method=method, route=route).observe(seconds)


def observe_rate_limited(scope: str) -> None:
    """Записывает отказ по превышению частоты."""
    rate_limited_total.labels(scope=scope).inc()


def observe_moderation(outcome: str) -> None:
    """Записывает исход проверки контента: allowed, blocked или unchecked."""
    moderation_verdicts_total.labels(outcome=outcome).inc()


def observe_search_degraded(layers: list[str]) -> None:
    """Записывает просевшие слои поиска."""
    for layer in layers:
        search_degraded_total.labels(layer=layer).inc()


def observe_llm(model: str, prompt_tokens: int, completion_tokens: int, cost_usd: float) -> None:
    """Записывает расход модели."""
    llm_tokens_total.labels(model=model, kind="prompt").inc(prompt_tokens)
    llm_tokens_total.labels(model=model, kind="completion").inc(completion_tokens)
    if cost_usd:
        llm_cost_usd_total.labels(model=model).inc(cost_usd)


def observe_leo_turn(
    *,
    stop_reason: str | None,
    steps: int,
    debug_rounds: int,
    cost_usd: float,
) -> None:
    """Итог одного обращения к агенту.

    Исход именуется причиной остановки, а не «ошибкой»: доля остановок по
    каждому пределу — это и есть сигнал о том, что с агентом не так. Общий
    счётчик неудач скрыл бы, заклинил дебаг или задача была слишком большой.
    """
    leo_turns_total.labels(outcome=stop_reason or "answered").inc()
    leo_steps.observe(steps)
    leo_debug_rounds.observe(debug_rounds)
    leo_turn_cost_usd.observe(cost_usd)


def observe_leo_tool(tool: str, *, ok: bool) -> None:
    """Вызов инструмента агента."""
    leo_tool_calls_total.labels(tool=tool, ok=str(ok).lower()).inc()


def observe_indexnow(outcome: str, count: int) -> None:
    """Сколько адресов IndexNow прошло через прогон и с каким исходом."""
    if count > 0:
        indexnow_urls_total.labels(outcome=outcome).inc(count)


def observe_leo_node(node: str, seconds: float) -> None:
    """Длительность узла графа."""
    leo_node_seconds.labels(node=node).observe(seconds)


def observe_job(job: str, *, ok: bool, finished_at: float) -> None:
    """Записывает выполнение фоновой задачи.

    Отметка времени последнего успеха — единственный способ заметить, что
    задача перестала выполняться. Именно её отсутствие скрыло то, что
    планировщик задач вообще не был развёрнут: обе задачи по расписанию не
    выполнялись ни разу, и об этом не говорило ничего.
    """
    job_runs_total.labels(job=job, outcome="ok" if ok else "error").inc()
    if ok:
        job_last_success_timestamp.labels(job=job).set(finished_at)


def set_pool_gauges(checked_in: int, checked_out: int, overflow: int) -> None:
    """Обновляет показатели пула соединений."""
    db_pool_connections.labels(state="checked_in").set(checked_in)
    db_pool_connections.labels(state="checked_out").set(checked_out)
    db_pool_connections.labels(state="overflow").set(overflow)


def set_queue_depth(depth: int) -> None:
    """Обновляет длину очереди фоновых задач."""
    task_queue_depth.set(depth)


def render() -> tuple[bytes, str]:
    """Текущий срез метрик и его content-type."""
    return generate_latest(registry), CONTENT_TYPE_LATEST


def metrics_token() -> str | None:
    """Токен, которым закрыт эндпоинт метрик, если он задан."""
    token = settings.metrics_token
    return token.get_secret_value() if token else None
