"""Точка входа воркера TaskIQ.

Брокер узнаёт о задаче только тогда, когда её модуль импортирован. Сам
`app.core.tasks` их импортировать не может — задачи импортируют брокер, и
получилось бы кольцо, — поэтому список собран здесь, и воркер запускается
именно от этого модуля: `taskiq worker app.worker:broker`.

Вместе с задачами импортируется и реестр моделей — и это не формальность.
Связи SQLAlchemy объявлены строками (`relationship("RefreshToken")`), и
разрешаются они по классам, которые успели зарегистрироваться к первому
запросу. Каждый модуль задачи тянет только свои модели, а этого мало: воркер
падал на `User.refresh_tokens` в любой задаче, которая касалась базы, — то
есть во всех. Переиндексация поиска, обучение рекомендателя и уборка
чекпоинтов не выполнились ни разу и молчали об этом, потому что отметку об
успехе ставит только успешное завершение.

У API этой беды не было по случайности: он импортирует роутеры всех слайсов,
а через них — все модели. Полагаться на такую случайность нельзя, поэтому
здесь реестр импортируется явно.
"""

import app.models  # noqa: F401 — реестр моделей: связи ORM разрешаются по нему
from app.core.mail import send_email_task
from app.core.tasks import broker, scheduler
from app.core.telegram import send_task as send_telegram_task
from app.features.auth.jobs import adopt_avatar_task
from app.features.leo.jobs import purge_checkpoints
from app.features.news.jobs import (
    cluster,
    daily,
    discover,
    ingest,
    judge,
    monitor,
    write,
)
from app.features.notifications.jobs import broadcast_new_post, purge_notifications
from app.features.notifications.push.jobs import cleanup as push_cleanup
from app.features.notifications.push.jobs import deliver_due as push_deliver
from app.features.notifications.push.jobs import sweep_due as push_sweep
from app.features.payments.jobs import reconcile_payments
from app.features.privacy.jobs import purge_expired
from app.features.recsys.jobs import train_two_tower
from app.features.search.jobs import reindex_all, reindex_post, reindex_stale
from app.features.seo.indexnow.jobs import sync_task as indexnow_sync
from app.features.users.jobs import send_digests

__all__ = [
    "adopt_avatar_task",
    "broadcast_new_post",
    "broker",
    "cluster",
    "daily",
    "discover",
    "indexnow_sync",
    "ingest",
    "judge",
    "monitor",
    "purge_checkpoints",
    "purge_expired",
    "purge_notifications",
    "push_cleanup",
    "push_deliver",
    "push_sweep",
    "reconcile_payments",
    "reindex_all",
    "reindex_post",
    "reindex_stale",
    "scheduler",
    "send_digests",
    "send_email_task",
    "send_telegram_task",
    "train_two_tower",
    "write",
]
