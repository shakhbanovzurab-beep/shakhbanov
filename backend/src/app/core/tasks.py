"""Брокер TaskIQ и планировщик фоновых задач."""

from taskiq import TaskiqScheduler
from taskiq.schedule_sources import LabelScheduleSource
from taskiq_redis import ListQueueBroker, RedisAsyncResultBackend

from app.core.config import settings

result_backend: RedisAsyncResultBackend[object] = RedisAsyncResultBackend(
    redis_url=str(settings.redis_dsn),
    result_ex_time=60 * 60 * 24,
)
# socket_timeout=None обязателен. redis-py 8 по умолчанию ставит таймаут
# чтения в 5 секунд, а воркер ждёт задачу блокирующим BRPOP без ограничения
# времени: на пустой очереди чтение обрывалось таймаутом каждые пять секунд,
# taskiq-redis ловит только ConnectionError — и процесс воркера падал в цикле,
# не забирая ни одной задачи. Живость соединения вместо таймаута сторожит
# health_check_interval: redis-py сам пингует простаивающие соединения.
broker = ListQueueBroker(
    url=str(settings.redis_dsn),
    socket_timeout=None,
    health_check_interval=30,
).with_result_backend(result_backend)
scheduler = TaskiqScheduler(broker=broker, sources=[LabelScheduleSource(broker)])
