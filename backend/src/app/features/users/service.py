"""Профиль читателя, настройки, почта, удаление аккаунта и страница автора."""

from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    ConflictError,
    NotFoundError,
)
from app.core.logging import get_logger
from app.core.telegram_events import Person, report_account_deleted
from app.features.comments.models import Comment
from app.features.newsletter.models import Subscriber
from app.features.posts.models import Post, PostStats
from app.features.posts.queries import PostQueries
from app.features.users.email_change import EmailChangeService
from app.features.users.erasure import erase_external, forget_avatar
from app.features.users.mailing import consent
from app.features.users.mailing.models import ConsentSource
from app.features.users.models import User, UserSettings
from app.features.users.reauth import require_reauth, signs_in_with_service
from app.features.users.schemas import (
    AccountDelete,
    AuthorProfile,
    UserRead,
    UserSettingsUpdate,
    UserUpdate,
)
from app.shared.enums import Locale, PostStatus

log = get_logger(__name__)

# Сколько раз письмо с кодом уходит по одной заявке на смену почты. Без
# потолка кнопка «отправить ещё раз» превращает кабинет в бесплатный
# отправитель писем на любой чужой адрес.
MAX_EMAIL_CHANGE_SENDS: Final = 5
# Попытки ввода кода подтверждения — как у входа: шесть цифр без счётчика
# перебираются за минуты.
MAX_EMAIL_CHANGE_ATTEMPTS: Final = 5
# Столько ждём между письмами по одной заявке: почтовый ящик не должен
# наполняться кодами со скоростью нажатий на кнопку.
RESEND_COOLDOWN: Final = timedelta(seconds=60)

# Куда кладутся аватары в хранилище. Отдельный префикс не косметика: схема
# профиля принимает адрес только из него, и картинка из ветки вложений к
# комментариям аватаром стать не может.
AVATAR_PREFIX: Final = "avatars"


class UserService:
    """Читает и правит профиль, ведёт смену почты и удаление аккаунта."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # --- Чтение профиля ---

    async def profile(self, user: User) -> UserRead:
        """Профиль вместе с настройками и начатой сменой почты."""
        view = UserRead.model_validate(user)
        view.pending_email = await EmailChangeService(self._session).pending_view(user.id)
        view.service_login = await signs_in_with_service(self._session, user)
        return view

    # --- Правка профиля ---

    async def update_profile(self, user: User, payload: UserUpdate) -> UserRead:
        """Обновляет только переданные поля профиля.

        Правка отвергается, если профиль изменился после того, как клиент его
        прочитал. Кабинет открыт на телефоне и на ноутбуке одновременно чаще,
        чем кажется, и без этой сверки последнее сохранение молча затирало бы
        чужое — включая аватар, загруженный минуту назад с другого устройства.
        """
        fields = payload.model_dump(exclude_unset=True)
        expected = fields.pop("if_unmodified_since", None)
        if expected is not None and not self._same_version(user.updated_at, expected):
            raise ConflictError(
                "Профиль изменился в другой вкладке — обновите страницу",
                code="profile_stale",
            )

        old_avatar = user.avatar_url
        for field, value in fields.items():
            setattr(user, field, value)
        await self._session.commit()
        await self._session.refresh(user)

        if "avatar_url" in fields and old_avatar and old_avatar != user.avatar_url:
            await forget_avatar(old_avatar)
        return await self.profile(user)

    @staticmethod
    def _same_version(actual: datetime, expected: datetime) -> bool:
        """Совпадают ли версии профиля.

        Сравнение с допуском в секунду: `updated_at` приходит через JSON, и
        разрядность дробной части по дороге теряется. Требовать точного
        совпадения значило бы отвергать каждую вторую честную правку.
        """
        return abs((actual - expected).total_seconds()) < 1

    async def update_settings(
        self,
        user: User,
        payload: UserSettingsUpdate,
        *,
        ip: str | None = None,
    ) -> UserSettings:
        """Обновляет переключатели кабинета.

        Тумблер дайджеста не пишется напрямую: включить его — значит дать
        согласие на информационные письма, выключить — отозвать, и оба
        действия попадают в журнал согласий вместе с адресом.
        """
        current = user.settings
        if current is None:
            current = UserSettings()
            user.settings = current
        changes = payload.model_dump(exclude_unset=True)
        wanted = changes.pop("email_digest", None)
        for field, value in changes.items():
            setattr(current, field, value)
        if wanted is not None:
            consent.apply_choice(self._session, user, wanted, ConsentSource.SETTINGS, ip=ip)
        await self._session.commit()
        await self._session.refresh(current)
        return current

    # --- Аватар ---

    async def set_avatar(self, user: User, url: str) -> UserRead:
        """Ставит новый аватар и убирает прежний из хранилища.

        Прежний файл удаляется намеренно: он лежит на публичном CDN под
        неугадываемым именем, но именем, которое уже разошлось по кэшам и
        чужим страницам. Читатель, сменивший аватар, вправе рассчитывать, что
        старый перестанет существовать, а не просто перестанет показываться.
        """
        previous = user.avatar_url
        user.avatar_url = url
        await self._session.commit()
        await self._session.refresh(user)
        if previous and previous != url:
            await forget_avatar(previous)
        return await self.profile(user)

    async def clear_avatar(self, user: User) -> UserRead:
        """Убирает аватар: вместо картинки снова инициалы."""
        previous = user.avatar_url
        if previous is None:
            return await self.profile(user)
        user.avatar_url = None
        await self._session.commit()
        await self._session.refresh(user)
        await forget_avatar(previous)
        return await self.profile(user)

    # --- Удаление аккаунта ---

    async def delete_account(self, user: User, payload: AccountDelete) -> None:
        """Удаляет аккаунт по требованию его владельца.

        Политика сайта обещает удаление «в личном кабинете», и обещание это не
        декоративное: по 152-ФЗ отзыв согласия должен исполняться.

        Три преграды, и каждая закрывает свою дыру. Фраза подтверждения —
        собственный адрес читателя — отделяет осознанное действие от
        случайного нажатия. Пароль или код из письма подтверждают, что за
        клавиатурой владелец: access-токен живёт четверть часа и после кражи
        открывает кабинет, а удаление необратимо. Читателю, входящему через
        Яндекс ID или VK ID, достаточно адреса (`signs_in_with_service`). И
        проверка авторства
        материалов — потому что внешний ключ у них RESTRICT, и без неё запрос
        падал бы ошибкой базы вместо внятного ответа.

        Комментарии не удаляются вместе с автором: внешний ключ стоит
        `SET NULL`, и текст остаётся в ветке обсуждения без имени. Иначе уход
        одного участника рвал бы чужие разговоры в клочья.
        """
        if payload.confirmation.strip().lower() != user.email.strip().lower():
            raise ConflictError(
                "Введите адрес своей почты, чтобы подтвердить удаление",
                code="confirmation_mismatch",
            )
        if not await signs_in_with_service(self._session, user):
            await require_reauth(self._session, user, payload.password, code=payload.code)

        authored = (
            await self._session.scalar(
                select(func.count()).select_from(Post).where(Post.author_id == user.id),
            )
        ) or 0
        if authored:
            raise ConflictError(
                "У аккаунта есть материалы. Напишите нам — разберём вручную.",
                code="account_has_posts",
            )

        comments = (
            await self._session.scalar(
                select(func.count()).select_from(Comment).where(Comment.author_id == user.id),
            )
        ) or 0
        # Значения снимаются до удаления: после него читать из объекта нечего.
        user_id, email = user.id, user.email
        person = Person(name=user.display_name, email=email, locale=user.locale.value)
        avatar = user.avatar_url

        # Рассылка живёт своей таблицей и на пользователя не ссылается: без
        # этого шага удалённый аккаунт продолжал бы получать письма, а его
        # адрес — храниться у нас после отзыва согласия.
        await self._session.execute(
            update(Subscriber)
            .where(func.lower(Subscriber.email) == email.strip().lower())
            .where(Subscriber.unsubscribed_at.is_(None))
            .values(unsubscribed_at=datetime.now(UTC), is_confirmed=False),
        )

        await self._session.delete(user)
        await self._session.commit()

        # Всё, что переживает строку в базе: файл на CDN, счётчики в Redis,
        # вектор профиля в Qdrant. О каскадах они не знают.
        await erase_external(user_id, avatar)

        log.info("account_deleted", user_id=str(user_id), comments=comments)
        await report_account_deleted(person=person, comments=comments)

    # --- Публичная страница автора ---

    async def author_by_slug(self, slug: str, locale: Locale = Locale.RU) -> AuthorProfile:
        """Публичная страница автора со счётчиками на языке версии сайта.

        «О себе» и ссылки показываются, только пока читатель этого хочет:
        тумблер приватности в кабинете гасит именно рассказ о себе. Имя и
        аватар остаются — ими подписаны комментарии, и снимать подпись значило
        бы превращать обсуждение в набор анонимных реплик.
        """
        author = await self._session.scalar(select(User).where(User.slug == slug))
        if author is None:
            raise NotFoundError(f"Автор «{slug}» не найден")
        public = author.settings is None or author.settings.profile_public

        posts_count = (
            await self._session.scalar(
                select(func.count())
                .select_from(Post)
                .where(*self._authored(author.id, locale)),
            )
        ) or 0
        total_views = (
            await self._session.scalar(
                select(func.coalesce(func.sum(PostStats.views), 0))
                .select_from(PostStats)
                .join(Post, Post.id == PostStats.post_id)
                .where(*self._authored(author.id, locale)),
            )
        ) or 0

        english = locale == Locale.EN
        bio = (author.bio_en if english else None) or author.bio
        return AuthorProfile(
            id=author.id,
            display_name=(author.display_name_en if english else None) or author.display_name,
            slug=author.slug,
            bio=bio if public else None,
            avatar_url=author.avatar_url,
            # Ссылки закрывает тот же тумблер, что и «о себе»: и то и другое —
            # рассказ о себе посторонним, и гасить его надо целиком.
            links=author.links if public else {},
            posts_count=posts_count,
            total_views=int(total_views),
            joined_at=author.created_at,
        )

    @staticmethod
    def _authored(author_id: UUID, locale: Locale) -> tuple[ColumnElement[bool], ...]:
        """Материалы автора, которые видит читатель этой версии сайта."""
        return (
            Post.author_id == author_id,
            Post.status == PostStatus.PUBLISHED,
            PostQueries.in_locale(locale),
        )

    async def by_id(self, user_id: UUID) -> User:
        """Пользователь по идентификатору."""
        user = await self._session.get(User, user_id)
        if user is None:
            raise NotFoundError("Пользователь не найден")
        return user
