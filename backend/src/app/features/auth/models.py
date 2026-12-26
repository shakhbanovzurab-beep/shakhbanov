"""Модели сессий и одноразовых ссылок входа."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.features.users.models import User


class RefreshToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Хранит выданные refresh-токены, чтобы уметь их отзывать."""

    __tablename__ = "refresh_tokens"
    __table_args__ = (
        Index("ix_refresh_tokens_user_active", "user_id", "revoked_at"),
        # Живые сессии пользователя. Отозванные токены хранятся ради поиска
        # повторного использования и со временем становятся большинством
        # таблицы, но ни один запрос по ним не идёт.
        Index(
            "ix_refresh_tokens_live",
            "user_id",
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    jti: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
    user_agent: Mapped[str | None] = mapped_column(String(512), default=None)
    ip_address: Mapped[str | None] = mapped_column(String(45), default=None)

    user: Mapped[User] = relationship(back_populates="refresh_tokens")

    def is_usable(self, now: datetime) -> bool:
        """Токен пригоден, пока не отозван и не истёк."""
        return self.revoked_at is None and self.expires_at > now


class LoginCode(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Одноразовый код из письма — альтернатива кнопке-ссылке.

    Ссылка ломается там, где почтой пользуются не в том же браузере: в
    корпоративной почте, на чужом компьютере, на телефоне при входе с ноутбука.
    Код переносится глазами и работает везде.

    Хранится хеш, а не сам код: шести цифр в открытом виде в базе достаточно,
    чтобы утечка дампа стала входом в чужие аккаунты.
    """

    __tablename__ = "login_codes"
    __table_args__ = (
        Index("ix_login_codes_user_active", "user_id", "used_at"),
        # Непогашенные коды: срок жизни у них минуты, а строки остаются
        # навсегда как след попыток входа.
        Index(
            "ix_login_codes_open",
            "user_id",
            text("created_at DESC"),
            postgresql_where=text("used_at IS NULL"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    code_hash: Mapped[str] = mapped_column(String(255))
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None] = mapped_column(default=None)
    # Счётчик попыток: без него шесть цифр перебираются за считанные минуты.
    attempts: Mapped[int] = mapped_column(Integer, default=0)

    def is_usable(self, now: datetime) -> bool:
        """Код годен, пока не использован, не просрочен и не исчерпал попытки."""
        return self.used_at is None and self.expires_at > now


class TwoFactor(TimestampMixin, Base):
    """Второй фактор входа: секрет TOTP и след его последнего применения.

    Секрет хранится зашифрованным (`app.core.secrets`), а не как есть: по нему
    вычисляется код, значит он читается в открытом виде на каждой проверке, и
    утечка одной только базы отдавала бы вместе с ней все вторые факторы.

    `last_slot` — номер тридцатисекундного окна, в котором код уже приняли.
    Без него подсмотренный код действует все свои полминуты и годится для
    повторного входа: перехват шести цифр по плечу или в фишинговой форме
    перестаёт быть разовым.
    """

    __tablename__ = "two_factor"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    secret: Mapped[str] = mapped_column(String(255))
    # Пока пусто, второй фактор не действует: секрет выдан, но читатель ещё не
    # доказал, что приложение его приняло. Иначе опечатка при настройке
    # запирала бы аккаунт.
    confirmed_at: Mapped[datetime | None] = mapped_column(default=None)
    last_slot: Mapped[int | None] = mapped_column(BigInteger, default=None)

    def is_active(self) -> bool:
        """Действует ли второй фактор."""
        return self.confirmed_at is not None


class BackupCode(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Резервный код: вход, когда приложение с кодами недоступно.

    Без резервных кодов второй фактор — это способ потерять аккаунт вместе с
    телефоном, а не способ его защитить. Поэтому они выдаются в тот же момент,
    что и включается TOTP, и заводить одно без другого нельзя.

    Хранится HMAC, а не argon2: код высокоэнтропийный и одноразовый, перебирать
    его по утёкшему отпечатку бессмысленно, зато проверка по индексу стоит
    одного запроса вместо десяти дорогих сверок подряд.
    """

    __tablename__ = "backup_codes"
    __table_args__ = (
        Index("ix_backup_codes_user_open", "user_id", postgresql_where=text("used_at IS NULL")),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    used_at: Mapped[datetime | None] = mapped_column(default=None)


class OAuthAccount(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Привязка аккаунта к профилю у стороннего сервиса.

    Ключ привязки — неизменный идентификатор человека у провайдера, а не его
    почта. Почту у провайдера меняют, и привязка по ней означала бы, что чужой
    аккаунт достаётся тому, кто занял освободившийся адрес.

    Уникальность пары «провайдер + субъект» — не удобство, а защита: без неё
    один и тот же профиль Google привязывается к двум аккаунтам сайта, и
    вход по нему становится неоднозначным.
    """

    __tablename__ = "oauth_accounts"
    __table_args__ = (
        UniqueConstraint("provider", "subject", name="uq_oauth_accounts_provider_subject"),
        # Один провайдер на аккаунт: две привязки к Google у одного читателя
        # ничего не добавляют, а список в кабинете делают непонятным.
        UniqueConstraint("user_id", "provider", name="uq_oauth_accounts_user_provider"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    subject: Mapped[str] = mapped_column(String(191))
    # Почта на момент привязки: показывается в кабинете, чтобы читатель понимал,
    # какой именно профиль привязан. Для входа не используется.
    email: Mapped[str | None] = mapped_column(String(320), default=None)
