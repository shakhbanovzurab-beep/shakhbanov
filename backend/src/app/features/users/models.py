"""ORM-модели пользователей и их настроек."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.shared.enums import Locale, Theme, UserRole

if TYPE_CHECKING:
    from app.features.auth.models import RefreshToken


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Аккаунт читателя, автора или администратора."""

    __tablename__ = "users"
    # Индекс по `lower(email)`, а не по столбцу. Все обращения к почте идут
    # через нормализацию — вход, регистрация, ссылка в письмо, — и обычный
    # индекс по `email` их не обслуживал: EXPLAIN показывал Seq Scan на каждой
    # попытке входа. Заодно уникальность становится честной: `User@x.com` и
    # `user@x.com` больше не два разных аккаунта.
    __table_args__ = (
        Index("ix_users_email_lower", text("lower(email)"), unique=True),
        # Согласие либо действует, либо отозвано, но не то и другое разом.
        CheckConstraint(
            "marketing_consent_at IS NULL OR marketing_withdrawn_at IS NULL",
            name="marketing_consent_state",
        ),
    )

    email: Mapped[str] = mapped_column(String(320))
    password_hash: Mapped[str | None] = mapped_column(String(255), default=None)
    display_name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(140), unique=True, index=True)
    bio: Mapped[str | None] = mapped_column(Text, default=None)
    # Английские варианты имени и подписи — только для карточки автора под
    # статьёй. Отдельными столбцами, а не таблицей переводов: полей два, и
    # заводить ради них связь с языком значило бы усложнить чтение каждой
    # страницы. Пусто — значит перевода нет, и показывается основное значение:
    # локаль включается там, где для неё есть содержимое, а не наоборот.
    display_name_en: Mapped[str | None] = mapped_column(String(120), default=None)
    bio_en: Mapped[str | None] = mapped_column(Text, default=None)
    avatar_url: Mapped[str | None] = mapped_column(String(512), default=None)
    # Ссылки на внешние площадки: `{"github": "https://github.com/…", …}`.
    # Словарём, а не столбцом на площадку: набор площадок меняется чаще, чем
    # схема таблицы, а искать по ним не нужно ни одному запросу.
    links: Mapped[dict[str, str]] = mapped_column(
        JSONB,
        default=dict,
        server_default="{}",
    )
    role: Mapped[UserRole] = mapped_column(default=UserRole.READER, index=True)
    locale: Mapped[Locale] = mapped_column(default=Locale.RU)
    theme: Mapped[Theme] = mapped_column(default=Theme.SYSTEM)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(default=None)
    last_seen_at: Mapped[datetime | None] = mapped_column(default=None)

    # Версия сессий. Access-токен не хранится на сервере и до `exp` остаётся
    # действительным — отозвать его было нечем: смена пароля и выход со всех
    # устройств гасили только refresh, а прежний access жил ещё четверть часа.
    # Счётчик входит в токен и сверяется на каждом запросе: увеличение
    # обесценивает все ранее выданные токены разом.
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # Отметки согласий с формы регистрации. По 152-ФЗ нужно уметь показать,
    # что согласие было дано, и когда именно; адрес фиксируется там же, потому
    # что без него отметка времени ничего не доказывает.
    terms_accepted_at: Mapped[datetime | None] = mapped_column(default=None)
    # Согласие на информационные письма: три состояния, а не два. Заполнено
    # `marketing_consent_at` — согласие действует; `marketing_withdrawn_at` —
    # отозвано; оба пусты — его не давали. Меняются только через
    # `users.mailing.consent`, который пишет и журнал.
    marketing_consent_at: Mapped[datetime | None] = mapped_column(default=None)
    marketing_withdrawn_at: Mapped[datetime | None] = mapped_column(default=None)
    consent_ip: Mapped[str | None] = mapped_column(String(45), default=None)

    # Строка настроек создаётся при регистрации, но БД её не требует:
    # у аккаунтов, заведённых иначе, её может не быть.
    settings: Mapped["UserSettings | None"] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
        uselist=False,
    )
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )

    @property
    def email_verified(self) -> bool:
        """Подтверждён ли адрес.

        Кабинет показывает предупреждение неподтверждённому аккаунту, а точное
        время подтверждения наружу не нужно никому.
        """
        return self.email_verified_at is not None

    @property
    def has_password(self) -> bool:
        """Заведён ли у аккаунта пароль.

        Кабинету это нужно, чтобы знать, спрашивать ли пароль при удалении:
        у аккаунта, созданного ссылкой из письма, его нет вовсе.
        """
        return self.password_hash is not None

    @property
    def is_staff(self) -> bool:
        """Доступ в админку есть у всей редакции."""
        return self.role in {UserRole.AUTHOR, UserRole.EDITOR, UserRole.ADMIN}

    @property
    def is_editor(self) -> bool:
        """Право выпускать и модерировать чужой материал."""
        return self.role in {UserRole.EDITOR, UserRole.ADMIN}


class UserSettings(TimestampMixin, Base):
    """Пользовательские переключатели из вкладки «Настройки».

    Тумблера «тема как в системе» здесь нет намеренно. Тема — это три
    состояния, а не два: светлая, тёмная и «как в системе». Булев флаг рядом с
    `users.theme` описывал третье состояние вторым способом, и два источника
    правды неизбежно расходились: читатель выбирал тёмную в шапке, флаг
    оставался включённым, и на следующем устройстве тема снова уезжала за ОС.
    Осталось одно поле — `users.theme`.
    """

    __tablename__ = "user_settings"
    __table_args__ = (
        # День и час дайджеста приходят из формы и обязаны быть в диапазоне
        # календаря, а не только схемы: настройки правит и админка, и миграция.
        CheckConstraint("digest_weekday BETWEEN 0 AND 6", name="digest_weekday_range"),
        CheckConstraint("digest_hour BETWEEN 0 AND 23", name="digest_hour_range"),
        # Кого рассылка обходит каждый час. Без него холостой запуск читал бы
        # таблицу пользователей целиком — двадцать четыре раза в сутки.
        Index(
            "ix_user_settings_digest_due",
            "digest_sent_at",
            postgresql_where=text("email_digest"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )

    # --- Письма ---
    # Выключен, пока читатель не дал согласия: тумблер — канал согласия на
    # информационные письма, а не настройка с удобным значением по умолчанию.
    email_digest: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Понедельник — 0, как в `date.weekday()`.
    digest_weekday: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")
    digest_hour: Mapped[int] = mapped_column(SmallInteger, default=9, server_default="9")
    # Часовой пояс читателя: «утро вторника» у московского и калифорнийского
    # читателя — разные моменты, и рассылка по серверному времени приходила бы
    # половине подписчиков среди ночи.
    timezone: Mapped[str] = mapped_column(
        String(64),
        default="Europe/Moscow",
        server_default="Europe/Moscow",
    )
    # Когда дайджест последний раз ушёл этому читателю. Защита от дубля:
    # задача просыпается чаще, чем раз в неделю, и без отметки повторный
    # запуск в тот же час отправил бы второе письмо.
    digest_sent_at: Mapped[datetime | None] = mapped_column(default=None)

    # --- Ответы на комментарии ---
    # Две настройки, а не одна: колокольчик в кабинете и письмо на почту —
    # разные каналы с разной ценой ошибки. Читатель, отключивший письма,
    # обычно хочет видеть ответы на сайте, а не терять их вовсе.
    reply_notifications: Mapped[bool] = mapped_column(Boolean, default=True)
    reply_emails: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Колокольчик о новых статьях. Новости сюда не входят: их выпускает машина
    # до трёх в сутки, и звонок на каждую превратил бы ленту в шум.
    post_notifications: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default="true",
    )

    # --- Push на устройства ---
    # Включается не здесь, а подпиской устройства: разрешение даёт браузер, и
    # флаг «push включён» без подписки был бы обещанием, которое некому
    # исполнить. Здесь — только какие категории читатель хочет получать.
    # Push повторяет колокольчик: то, что выключено в нём, не звонит и на
    # устройство, потому что звонить не о чем.
    push_replies: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    push_reactions: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    push_posts: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    push_account: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    # --- Лента и приватность ---
    personalized_feed: Mapped[bool] = mapped_column(Boolean, default=True)
    # Видно ли имя и «о себе» на публичной странице автора и в обсуждениях.
    profile_public: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    user: Mapped[User] = relationship(back_populates="settings")


class EmailChangeRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Заявка на смену почты, ждущая подтверждения по коду.

    Адрес не меняется по одному запросу из кабинета. Почта — это ключ от
    аккаунта: вход по коду из письма идёт на неё же, и подмена адреса одним
    PATCH'ем превращала бы угнанную вкладку в полноценный захват аккаунта.
    Поэтому новый адрес подтверждается кодом, который уходит **на него**, а
    старому адресу отправляется предупреждение о начатой смене.

    Хранится хеш кода, а не код: шесть цифр в открытом виде в дампе — это
    готовый список заявок, которые можно подтвердить за владельца.
    """

    __tablename__ = "email_change_requests"
    __table_args__ = (
        # Открытая заявка читателя: её ищет и подтверждение, и отмена, и
        # повторная отправка. Погашенные заявки остаются следом и со временем
        # становятся большинством таблицы.
        Index(
            "ix_email_change_open",
            "user_id",
            text("created_at DESC"),
            postgresql_where=text("used_at IS NULL AND cancelled_at IS NULL"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    new_email: Mapped[str] = mapped_column(String(320))
    code_hash: Mapped[str] = mapped_column(String(255))
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None] = mapped_column(default=None)
    cancelled_at: Mapped[datetime | None] = mapped_column(default=None)
    # Счётчик попыток ввода: шесть цифр без него перебираются за минуты.
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    # Сколько писем ушло по этой заявке. Кнопка «отправить ещё раз» без
    # потолка превращает кабинет в бесплатный отправитель писем на любой
    # чужой адрес.
    sends: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    requested_ip: Mapped[str | None] = mapped_column(String(45), default=None)

    def is_open(self, now: datetime) -> bool:
        """Заявка ещё ждёт подтверждения."""
        return self.used_at is None and self.cancelled_at is None and self.expires_at > now
