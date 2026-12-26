"""Схемы пользователей и их настроек."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.core.config import settings
from app.features.users.links import NETWORKS, LinkError
from app.features.users.links import clean as clean_links
from app.shared.enums import Locale, Theme, UserRole
from app.shared.usertext import normalize_user_text, visible_length

# Пределы полей профиля. Живут здесь, а не в модели: длину проверяет схема, а
# столбец лишь хранит уже проверенное.
NAME_MIN_LENGTH = 2
NAME_MAX_LENGTH = 60
BIO_MAX_LENGTH = 500

# Ссылки профиля: набор площадок закрыт, значение каждой — уже проверенный
# адрес. Разбор и проверка живут в `links`, схема лишь зовёт их и переводит
# отказ в ошибку валидации, понятную клиенту.
ProfileLinks = Annotated[dict[str, str], Field(max_length=len(NETWORKS))]

# Часовые пояса берутся из базы IANA, а не из своего списка: список устареет
# на первой же реформе перевода часов, а база приезжает с системой.
_TIMEZONES = available_timezones()


def _clean_line(raw: str) -> str:
    """Однострочное поле профиля: нормализация и склейка переносов.

    Имя показывается рядом с каждым комментарием и в шапке. Перевод строки в
    нём ломает вёрстку у всех, кто это имя видит, поэтому строка остаётся
    строкой.
    """
    return normalize_user_text(raw.replace("\n", " ")).strip()


class UserSettingsRead(BaseModel):
    """Переключатели вкладки «Настройки».

    Темы здесь нет: она живёт в профиле (`users.theme`) и имеет три
    состояния, а не два.
    """

    model_config = ConfigDict(from_attributes=True)

    email_digest: bool = False
    digest_weekday: int = 1
    digest_hour: int = 9
    timezone: str = "Europe/Moscow"
    reply_notifications: bool = True
    reply_emails: bool = True
    post_notifications: bool = True
    push_replies: bool = True
    push_reactions: bool = True
    push_posts: bool = True
    push_account: bool = True
    personalized_feed: bool = True
    profile_public: bool = True


class UserSettingsUpdate(BaseModel):
    """Частичное обновление настроек."""

    model_config = ConfigDict(extra="forbid")

    email_digest: bool | None = None
    digest_weekday: Annotated[int | None, Field(ge=0, le=6)] = None
    digest_hour: Annotated[int | None, Field(ge=0, le=23)] = None
    timezone: Annotated[str | None, Field(max_length=64)] = None
    reply_notifications: bool | None = None
    reply_emails: bool | None = None
    post_notifications: bool | None = None
    push_replies: bool | None = None
    push_reactions: bool | None = None
    push_posts: bool | None = None
    push_account: bool | None = None
    personalized_feed: bool | None = None
    profile_public: bool | None = None

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str | None) -> str | None:
        """Пояс должен существовать в базе IANA.

        Иначе задача рассылки падала бы на `ZoneInfo` в момент отправки — то
        есть спустя неделю после того, как читатель ввёл опечатку, и не у него,
        а у воркера.
        """
        if value is None:
            return None
        if value not in _TIMEZONES:
            message = "Неизвестный часовой пояс"
            raise ValueError(message)
        return value


class PendingEmailChange(BaseModel):
    """Начатая смена почты, ждущая кода с нового адреса."""

    new_email: str
    expires_at: datetime
    # Сколько раз письмо уже отправлялось: кнопка «отправить ещё раз» гаснет,
    # когда предел исчерпан, а не отвечает отказом после нажатия.
    sends_left: int


class UserRead(BaseModel):
    """Профиль пользователя для собственного кабинета."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    display_name: str
    slug: str
    bio: str | None = None
    avatar_url: str | None = None
    role: UserRole
    locale: Locale
    theme: Theme
    created_at: datetime
    # Метка последней правки профиля. Клиент возвращает её в PATCH, и сервер
    # отвергает правку, сделанную поверх чужой: кабинет открыт на телефоне и
    # на ноутбуке одновременно чаще, чем кажется.
    updated_at: datetime
    email_verified: bool = False
    # Сам хеш наружу не уходит никогда; кабинету достаточно знать, что пароль
    # есть, — от этого зависит, спрашивать ли его при удалении аккаунта.
    has_password: bool = False
    # Входит через Яндекс ID или VK ID: удаление аккаунта подтверждается
    # одной своей почтой, без пароля и кода из письма.
    service_login: bool = False
    pending_email: PendingEmailChange | None = None
    links: ProfileLinks = Field(default_factory=dict)
    settings: UserSettingsRead = Field(default_factory=UserSettingsRead)

    @field_validator("settings", mode="before")
    @classmethod
    def _default_settings(cls, value: object) -> object:
        """Аккаунт без строки настроек получает значения по умолчанию."""
        return UserSettingsRead() if value is None else value


class AccountDelete(BaseModel):
    """Подтверждение удаления собственного аккаунта.

    Подтвердить можно двумя способами, и оба обязательны по обстоятельствам:
    аккаунт с паролем называет пароль, аккаунт, заведённый ссылкой из письма, —
    код, который перед этим запрошен на его собственный адрес. Без второго
    способа удаление было бы закрыто для тех, у кого пароля нет вовсе; без
    первого — открыто для любой украденной вкладки.

    Фраза подтверждения проверяется здесь же: она отделяет осознанное действие
    от случайного нажатия и не заменяет ни пароль, ни код.
    """

    model_config = ConfigDict(extra="forbid")

    password: Annotated[str | None, Field(max_length=128)] = None
    code: Annotated[str | None, Field(max_length=16)] = None
    confirmation: Annotated[str, Field(max_length=64)]


class UserPublic(BaseModel):
    """Публичный профиль автора."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    display_name: str
    slug: str
    bio: str | None = None
    avatar_url: str | None = None
    links: ProfileLinks = Field(default_factory=dict)


class UserUpdate(BaseModel):
    """Правка профиля из кабинета."""

    model_config = ConfigDict(extra="forbid")

    display_name: Annotated[str | None, Field(max_length=NAME_MAX_LENGTH * 4)] = None
    bio: Annotated[str | None, Field(max_length=BIO_MAX_LENGTH * 4)] = None
    avatar_url: Annotated[str | None, Field(max_length=512)] = None
    links: ProfileLinks | None = None
    locale: Locale | None = None
    theme: Theme | None = None
    # Версия, поверх которой правит клиент. Необязательна: правка одного поля
    # из тумблера темы конфликтовать ни с чем не может.
    if_unmodified_since: datetime | None = None

    @field_validator("display_name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        """Имя нормализуется, и длина меряется по видимым знакам.

        Верхний предел схемы вчетверо больше настоящего намеренно: до
        нормализации ту же строку можно набрать невидимыми символами, и
        отвергать её нужно за длину, а не за размер тела запроса.
        """
        if value is None:
            return None
        name = _clean_line(value)
        length = visible_length(name)
        if length < NAME_MIN_LENGTH:
            message = f"Имя короче {NAME_MIN_LENGTH} символов"
            raise ValueError(message)
        if length > NAME_MAX_LENGTH:
            message = f"Имя длиннее {NAME_MAX_LENGTH} символов"
            raise ValueError(message)
        return name

    @field_validator("links")
    @classmethod
    def _clean_links(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        """Проверяет площадки и приводит адреса к каноничному виду.

        Отказ переводится в обычную ошибку валидации: клиенту нужно знать, что
        не так именно с этим полем, а не получить пятисотку на сохранении
        профиля.
        """
        if value is None:
            return None
        try:
            return clean_links(value)
        except LinkError as error:
            raise ValueError(str(error)) from error

    @field_validator("bio")
    @classmethod
    def _clean_bio(cls, value: str | None) -> str | None:
        """«О себе»: переносы строк сохраняются, длина — по видимым знакам."""
        if value is None:
            return None
        bio = normalize_user_text(value)
        if not bio:
            return None
        if visible_length(bio) > BIO_MAX_LENGTH:
            message = f"«О себе» длиннее {BIO_MAX_LENGTH} символов"
            raise ValueError(message)
        return bio

    @field_validator("avatar_url")
    @classmethod
    def _own_cdn_only(cls, value: str | None) -> str | None:
        """Аватар живёт только в своём хранилище.

        Раньше поле принимало любую строку длиной до 512 знаков. Аватар
        показывается рядом с каждым комментарием автора, поэтому чужой адрес
        превращался в счётчик посещений: владелец профиля узнавал адрес и
        браузер каждого, кто открыл ветку с его репликой.
        """
        if value is None or not value.strip():
            return None
        candidate = value.strip()
        allowed = settings.s3_public_base_url.rstrip("/")
        if not candidate.startswith(f"{allowed}/avatars/"):
            message = "Аватар загружается через форму профиля"
            raise ValueError(message)
        return candidate

    @model_validator(mode="after")
    def _not_empty(self) -> "UserUpdate":
        """Пустая правка — ошибка клиента, а не запись без изменений."""
        touched = self.model_dump(exclude_unset=True)
        touched.pop("if_unmodified_since", None)
        if not touched:
            message = "Нечего сохранять"
            raise ValueError(message)
        return self


class EmailChangeStart(BaseModel):
    """Заявка на смену почты.

    Подтвердить намерение можно паролем или кодом — смотря что у аккаунта
    есть. Живой сессии для смены адреса недостаточно: почта это ключ от
    аккаунта, вход по коду идёт на неё же, и смена одним запросом из кабинета
    превращала бы угнанную вкладку в захват.
    """

    model_config = ConfigDict(extra="forbid")

    new_email: EmailStr
    password: Annotated[str | None, Field(max_length=128)] = None
    code: Annotated[str | None, Field(max_length=16)] = None


class EmailChangeConfirm(BaseModel):
    """Подтверждение нового адреса кодом из письма."""

    model_config = ConfigDict(extra="forbid")

    code: Annotated[str, Field(min_length=4, max_length=16)]


class ConfirmCodeRequest(BaseModel):
    """Запрос кода подтверждения критического действия."""

    model_config = ConfigDict(extra="forbid")

    purpose: Literal["delete_account", "change_email"]


class DigestUnsubscribe(BaseModel):
    """Отписка от дайджеста по ссылке из письма."""

    model_config = ConfigDict(extra="forbid")

    token: Annotated[str, Field(min_length=16, max_length=2048)]


class AuthorProfile(UserPublic):
    """Страница автора со счётчиками."""

    posts_count: int = 0
    total_views: int = 0
    joined_at: datetime
