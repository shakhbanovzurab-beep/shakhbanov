"""Комментарии: публикация, дерево обсуждения, голоса и модерация.

Сервис собран из подфич, у каждой свой модуль: дерево обсуждения (`thread`),
реплики автора (`publishing`), голоса (`voting`), очередь премодерации
(`queue`). Правила — глубина, окно правки, подсчёт голосов — в `rules`.
"""

from app.features.comments.service.publishing import CommentPublishing
from app.features.comments.service.queue import CommentModerationQueue
from app.features.comments.service.thread import CommentThread
from app.features.comments.service.voting import CommentVoting


class CommentService(CommentThread, CommentPublishing, CommentVoting, CommentModerationQueue):
    """Владеет деревом обсуждения и очередью премодерации."""
