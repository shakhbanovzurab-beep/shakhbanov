"""Реплики автора: публикация, правка и удаление — каждая через модерацию."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.errors import (
    ConflictError,
    ContentRejectedError,
    NotFoundError,
    PermissionDeniedError,
)
from app.core.logging import get_logger
from app.core.telegram import report_abuse
from app.core.telegram_events import Person, report_comment
from app.features.comments.models import Comment, CommentAttachment
from app.features.comments.moderation import Screening, screen
from app.features.comments.notify import announce_reply
from app.features.comments.schemas import CommentCreate, CommentUpdate
from app.features.comments.service.base import CommentServiceBase
from app.features.comments.service.rules import DELETED_BODY_HTML, EDIT_WINDOW, MAX_DEPTH
from app.features.posts.models import Post
from app.features.users.models import User
from app.shared.content import render_user_markdown
from app.shared.enums import Locale, ModerationStatus
from app.shared.moderation import ContentGuard
from app.shared.usertext import normalize_user_text, visible_length

log = get_logger(__name__)

# Модерации показываются только картинки: остальные типы вложений гардрейл
# не читает, и отдавать ему pdf смысла нет.
_MODERATED_PREFIX = "image/"


class CommentPublishing(CommentServiceBase):
    """Публикует, правит и убирает реплики автора."""

    async def create(
        self,
        post_id: UUID,
        payload: CommentCreate,
        user: User,
        guard: ContentGuard | None = None,
        *,
        locale: Locale = Locale.RU,
    ) -> Comment:
        """Публикует комментарий, если он прошёл модерацию.

        Проверка живёт здесь, а не в эндпоинте, намеренно: создать комментарий
        можно только через этот метод, поэтому обойти её нельзя ни другим
        маршрутом, ни своим клиентом.

        Реплика ложится в обсуждение языковой версии, с которой пришла. Версии
        на этом языке нет — нет и обсуждения: ответ тот же, что на
        несуществующий материал.
        """
        post = await self._session.get(Post, post_id, options=[selectinload(Post.translations)])
        if post is None or not post.is_public or post.translation(locale) is None:
            raise NotFoundError("Материал не найден")

        body_md = self._clean_body(payload.body_md)
        depth = await self._depth_for(post_id, payload.parent_id, locale)
        attachments = await self._load_attachments(payload.attachment_ids, user)
        screening = await self._screen(body_md, attachments, guard, user)

        # Комментарий — недоверенный ввод: рендерим парсером, который
        # экранирует сырой HTML.
        comment = Comment(
            post_id=post_id,
            locale=locale,
            author_id=user.id,
            parent_id=payload.parent_id,
            body_md=body_md,
            body_html=render_user_markdown(body_md),
            depth=depth,
            # Проверенный комментарий виден читателям сразу: вердикт модели
            # окончателен, и держать его в очереди было бы нечестно — человек
            # всё равно не добавил бы к проверке ничего нового. В очередь
            # попадает только то, что проверить не удалось.
            status=(ModerationStatus.APPROVED if screening.checked else ModerationStatus.PENDING),
            ai_spam_score=screening.verdict.spam_score,
            ai_toxicity_score=screening.verdict.toxicity_score,
            ai_verdict=screening.note,
        )
        self._session.add(comment)
        await self._session.flush()

        for attachment in attachments:
            attachment.comment_id = comment.id
        await self._session.commit()
        await self._session.refresh(comment, ["attachments"])

        # Сообщение владельцу — после коммита и только о том, что записано.
        # Комментарий, ушедший в очередь, требует от него действия, поэтому
        # молчать о непроверенном нельзя.
        await report_comment(
            person=Person(name=user.display_name, email=user.email, locale=user.locale.value),
            post_slug=post.slug,
            pending=comment.status == ModerationStatus.PENDING,
        )
        # Извещение адресата — после коммита и только о видимой реплике.
        # Непроверенная ждёт модератора, и письмо о ней увело бы адресата на
        # страницу, где ничего нет.
        await announce_reply(self._session, comment)
        return comment

    @staticmethod
    def _clean_body(raw: str) -> str:
        """Нормализует текст и проверяет длину по видимым знакам.

        Лимит меряется после нормализации: до неё тысячу символов можно
        набрать невидимыми пробелами нулевой ширины, а видимого текста при
        этом останется на две строки.
        """
        body = normalize_user_text(raw)
        if not body:
            raise ConflictError("Комментарий пустой", code="empty_comment")
        if visible_length(body) > settings.comment_max_chars:
            raise ContentRejectedError(
                f"Комментарий длиннее {settings.comment_max_chars} символов — сократите текст",
                code="comment_too_long",
            )
        return body

    async def _depth_for(self, post_id: UUID, parent_id: UUID | None, locale: Locale) -> int:
        """Глубина ветки для ответа на комментарий из того же обсуждения."""
        if parent_id is None:
            return 0
        parent = await self._session.get(Comment, parent_id)
        if parent is None or parent.post_id != post_id or parent.locale != locale:
            raise NotFoundError("Комментарий, на который отвечаете, не найден")
        if parent.depth >= MAX_DEPTH:
            raise ConflictError("Слишком глубокая ветка обсуждения", code="depth_exceeded")
        return parent.depth + 1

    async def _load_attachments(
        self,
        attachment_ids: list[UUID],
        user: User,
    ) -> list[CommentAttachment]:
        """Свои свободные вложения по идентификаторам — в порядке запроса.

        Уже привязанный к чужому комментарию файл не отдаётся: иначе картинку,
        прошедшую модерацию в одном обсуждении, можно было бы переставить в
        другое, а заодно и увести из чужого комментария. Проверяется и тот, кто
        загрузил: свободное вложение — тоже чужое, если его загрузил не ты.
        """
        if not attachment_ids:
            return []
        rows = (
            await self._session.scalars(
                select(CommentAttachment).where(
                    CommentAttachment.id.in_(attachment_ids),
                    CommentAttachment.comment_id.is_(None),
                    CommentAttachment.uploaded_by_id == user.id,
                ),
            )
        ).all()
        found = {row.id: row for row in rows}
        return [found[key] for key in attachment_ids if key in found]

    async def _screen(
        self,
        body_md: str,
        attachments: list[CommentAttachment],
        guard: ContentGuard | None,
        user: User,
    ) -> Screening:
        """Прогоняет комментарий через модерацию и отклоняет нарушения."""
        images = [
            f"{settings.s3_public_base_url}/{row.storage_key}"
            for row in attachments
            if row.content_type.startswith(_MODERATED_PREFIX)
        ][: settings.moderation_max_images]

        screening = await screen(body_md, images, guard)
        if screening.allowed:
            return screening

        # Отклонённый текст не сохраняется: показывать его негде, а писать в
        # базу всё, что присылает поток спама, — лишний расход на ровном месте.
        log.info(
            "comment_rejected",
            author_id=str(user.id),
            reason=screening.reason,
            checked=screening.checked,
            images=len(images),
        )
        await report_abuse(
            "moderation",
            identity=str(user.id),
            detail=screening.reason,
        )
        raise ContentRejectedError(
            f"Комментарий не опубликован: {screening.reason}. "
            "Отредактируйте текст и попробуйте ещё раз.",
        )

    async def _own(self, comment_id: UUID, user: User) -> Comment:
        """Свой комментарий — без оглядки на окно правки."""
        comment = await self._session.get(Comment, comment_id)
        if comment is None:
            raise NotFoundError("Комментарий не найден")
        if comment.author_id != user.id:
            raise PermissionDeniedError("Менять можно только свой комментарий")
        return comment

    async def _own_editable(self, comment_id: UUID, user: User) -> Comment:
        """Свой комментарий, который ещё разрешено править.

        Окно правки закрывается, чтобы под уже отвеченной репликой не
        появился другой текст. К удалению это не относится: забрать своё
        слово автор вправе когда угодно, а разговор под ним не рассыпается —
        на месте удалённого остаётся заглушка.
        """
        comment = await self._own(comment_id, user)
        if datetime.now(UTC) >= self._editable_until(comment):
            raise ConflictError(
                f"Править комментарий можно "
                f"в первые {int(EDIT_WINDOW.total_seconds() // 60)} минут",
                code="edit_window_closed",
            )
        return comment

    async def update(
        self,
        comment_id: UUID,
        payload: CommentUpdate,
        user: User,
        guard: ContentGuard | None = None,
    ) -> Comment:
        """Новая редакция комментария.

        Правка проходит ту же модерацию, что и публикация: иначе безобидный
        комментарий можно было бы отправить, дождаться одобрения и переписать
        во что угодно.
        """
        comment = await self._own_editable(comment_id, user)
        body_md = self._clean_body(payload.body_md)
        attachments = list(comment.attachments)
        screening = await self._screen(body_md, attachments, guard, user)

        comment.body_md = body_md
        comment.body_html = render_user_markdown(body_md)
        comment.ai_spam_score = screening.verdict.spam_score
        comment.ai_toxicity_score = screening.verdict.toxicity_score
        comment.ai_verdict = screening.note
        if not screening.checked:
            # Непроверенную правку показывать нельзя — она ждёт модератора,
            # как и непроверенная публикация.
            comment.status = ModerationStatus.PENDING
        await self._session.commit()
        await self._session.refresh(comment, ["attachments"])
        return comment

    async def remove(self, comment_id: UUID, user: User) -> None:
        """Убирает комментарий автора.

        Ветка с ответами не удаляется целиком: под ней уже говорят другие
        люди, и снести их реплики вместе со своей репликой автор не вправе.
        В этом случае остаётся заглушка, и разговор не рассыпается.
        """
        comment = await self._own(comment_id, user)
        replies = await self._session.scalar(
            select(func.count()).select_from(Comment).where(Comment.parent_id == comment_id),
        )
        if replies:
            comment.body_md = ""
            comment.body_html = DELETED_BODY_HTML
            comment.ai_verdict = None
            for attachment in list(comment.attachments):
                await self._session.delete(attachment)
        else:
            await self._session.delete(comment)
        await self._session.commit()
