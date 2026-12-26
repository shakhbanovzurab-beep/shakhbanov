"""Схемы аутентификации."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app.features.auth.passwords import MAX_LENGTH, MIN_LENGTH, ensure_strong
from app.features.users.schemas import UserRead

# Пароль, который принимается на входе: длину проверяем, но правила сложности
# не применяем. Иначе аккаунты, заведённые до ужесточения требований, потеряли
# бы доступ, ничего не нарушив.
Password = Annotated[str, Field(min_length=MIN_LENGTH, max_length=MAX_LENGTH)]

# Пароль, который заводится заново: здесь правила обязательны.
StrongPassword = Annotated[
    str,
    Field(min_length=MIN_LENGTH, max_length=MAX_LENGTH),
    AfterValidator(ensure_strong),
]

# Токен виджета Turnstile. Cloudflare не фиксирует длину, но ограничение сверху
# нужно, чтобы в проверку не уходило произвольно большое тело.
CaptchaToken = Annotated[str | None, Field(max_length=4096)]

# Согласие на обработку персональных данных — обязательное поле формы: без
# него регистрация не начинается. Literal[True] отвергает false на уровне схемы.
AcceptedTerms = Annotated[Literal[True], Field(description="Согласие с документами сайта")]


class RegisterRequest(BaseModel):
    """Регистрация по почте и паролю."""

    email: EmailStr
    password: StrongPassword
    display_name: Annotated[str, Field(min_length=2, max_length=120)]
    accepted_terms: AcceptedTerms
    marketing_consent: bool = False
    captcha_token: CaptchaToken = None


class EmailStart(BaseModel):
    """Единый вход по почте: и вход, и регистрация начинаются здесь.

    Согласие обязательно для всех: ответ не говорит, есть ли аккаунт, и
    форма не знает, входит читатель или регистрируется.
    """

    email: EmailStr
    accepted_terms: AcceptedTerms
    marketing_consent: bool = False
    captcha_token: CaptchaToken = None


class LoginRequest(BaseModel):
    """Вход по почте и паролю."""

    email: EmailStr
    password: Password
    captcha_token: CaptchaToken = None


class LoginCodeRequest(BaseModel):
    """Запрос кода для входа без пароля."""

    email: EmailStr
    captcha_token: CaptchaToken = None


class CodeConsume(BaseModel):
    """Вход по коду из письма.

    Капчи здесь нет намеренно: читатель уже прошёл её на форме, откуда ушло
    письмо, а перебор шести цифр останавливает счётчик попыток самого кода.
    """

    email: EmailStr
    # Пробелы читатель приносит из письма вместе с кодом — их снимает сервис.
    code: Annotated[str, Field(min_length=4, max_length=16)]


class RefreshRequest(BaseModel):
    """Обновление пары токенов.

    Токен необязателен: браузер держит его в httpOnly-cookie и прочитать его
    из скрипта не может. Прежде поле было обязательным — и клиент в браузере
    не мог обновить сессию вовсе: access-токен истекал через четверть часа, и
    читатель молча становился гостем при живом refresh-токене в cookie.
    """

    model_config = ConfigDict(extra="forbid")

    refresh_token: Annotated[str | None, Field(min_length=16, max_length=2048)] = None


class TokenPair(BaseModel):
    """Пара токенов и профиль вошедшего пользователя."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # noqa: S105 — это тип схемы, а не секрет
    expires_in: int
    user: UserRead
    # Код из письма завершил регистрацию нового аккаунта — интерфейс
    # встречает такого читателя иначе, чем вернувшегося.
    registered: bool = False


class PasswordChange(BaseModel):
    """Смена пароля из вкладки «Безопасность».

    Текущий пароль необязателен в схеме, а не в жизни: у аккаунта, заведённого
    ссылкой из письма, его нет вовсе, и такой читатель здесь пароль заводит, а
    не меняет. Требовать поле, которое он не может заполнить, значило бы
    закрыть ему единственный путь к паролю. Проверку делает сервис — он один
    знает, есть ли у аккаунта пароль.
    """

    model_config = ConfigDict(extra="forbid")

    current_password: Password | None = None
    new_password: StrongPassword


class SessionRead(BaseModel):
    """Живая сессия во вкладке «Безопасность»."""

    id: UUID
    browser: str
    os: str
    # Адрес урезан до подсети: читателю нужно узнать своё устройство, а не
    # получить точку на карте — и не отдать её чужому глазу у экрана.
    ip_hint: str | None = None
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    is_current: bool = False


class ReauthRequest(BaseModel):
    """Подтверждение личности перед изменением способа входа.

    Пароль или код — смотря что у аккаунта есть. Пустое тело допустимо
    схемой, но не сервисом: он один знает, чем именно этот аккаунт
    подтверждает действия.
    """

    model_config = ConfigDict(extra="forbid")

    password: Annotated[str | None, Field(max_length=128)] = None
    code: Annotated[str | None, Field(max_length=16)] = None


class TwoFactorCode(BaseModel):
    """Код второго фактора: шесть цифр из приложения или резервный код.

    Одно поле на оба вида кода намеренно. Читатель, у которого нет телефона
    под рукой, не должен искать вторую форму — он вводит то, что у него есть,
    а различает их сервер.
    """

    model_config = ConfigDict(extra="forbid")

    code: Annotated[str, Field(min_length=6, max_length=32)]


class TwoFactorSetup(BaseModel):
    """Начатая настройка второго фактора."""

    # Секрет показывается один раз и только владельцу: он же спрятан в QR, но
    # приложение на том же устройстве QR отсканировать не может.
    secret: str
    otpauth_uri: str
    qr_svg: str


class TwoFactorState(BaseModel):
    """Состояние второго фактора во вкладке «Безопасность»."""

    enabled: bool
    # Сколько резервных кодов осталось. Ноль — это повод выпустить новые
    # заранее, а не в тот момент, когда телефон уже потерян.
    backup_codes_left: int


class BackupCodes(BaseModel):
    """Свежевыпущенные резервные коды. Показываются один раз."""

    codes: list[str]


class OAuthProvider(BaseModel):
    """Способ входа через сторонний сервис, доступный прямо сейчас."""

    key: str
    title: str
    # Идентификатор приложения у провайдера. Не секрет: он и так виден в
    # адресе авторизации, а фирменной кнопке нужен, чтобы отрисоваться.
    client_id: str


class OAuthStart(BaseModel):
    """Куда отправить читателя, чтобы он подтвердил вход у провайдера.

    `state`, отпечаток PKCE и адрес возврата — для фирменного виджета, который
    открывает провайдера сам (VK ID One Tap): `code_verifier` остаётся в
    cookie, и обменивает код по-прежнему сервер.
    """

    url: str
    state: str
    code_challenge: str
    redirect_uri: str


class OAuthCode(BaseModel):
    """Код авторизации, который фирменный виджет получил от провайдера."""

    model_config = ConfigDict(extra="forbid")

    code: Annotated[str, Field(min_length=1, max_length=2048)]
    state: Annotated[str, Field(min_length=1, max_length=128)]
    device_id: Annotated[str | None, Field(max_length=256)] = None


class OAuthToken(BaseModel):
    """Access-токен, который фирменная кнопка Яндекса отдала странице."""

    model_config = ConfigDict(extra="forbid")

    access_token: Annotated[str, Field(min_length=1, max_length=2048)]


class OAuthSignupConsent(BaseModel):
    """Согласия нового читателя, вошедшего через сервис.

    Те же две галочки, что у формы почты: обработка данных — обязательно,
    рассылка — по желанию. Закон не даёт собирать оба согласия одной.
    """

    model_config = ConfigDict(extra="forbid")

    accepted_terms: AcceptedTerms
    marketing_consent: bool = False


class OAuthResult(BaseModel):
    """Чем кончился вход через сервис.

    `signed_in` — сессия открыта; `consent` — новый читатель ставит галочки
    согласий; `link` — почта совпала с аккаунтом, но провайдер её не
    подтверждал, и нужен код из письма.
    """

    status: Literal["signed_in", "consent", "link"]
    provider: str
    # Аккаунт заведён этим запросом: кабинет поприветствует новичка.
    registered: bool = False


class OAuthCallback(BaseModel):
    """Что провайдер приносит на адрес возврата.

    Всё необязательно: при отказе приходит только `error`, а `device_id`
    знает лишь VK ID. Пределы длины — не формат провайдера, а потолок для
    строки, пришедшей снаружи.
    """

    code: Annotated[str | None, Field(max_length=2048)] = None
    state: Annotated[str | None, Field(max_length=128)] = None
    device_id: Annotated[str | None, Field(max_length=256)] = None
    error: Annotated[str | None, Field(max_length=128)] = None


class OAuthLinkConfirm(BaseModel):
    """Код из письма, подтверждающий подключение сервиса к аккаунту.

    Профиль, который подключается, в теле не передаётся: он лежит в
    подписанной cookie браузера, начавшего вход, и подменить его запросом
    нельзя.
    """

    model_config = ConfigDict(extra="forbid")

    code: Annotated[str, Field(min_length=4, max_length=16)]


class OAuthLink(BaseModel):
    """Подключённый сервис во вкладке «Безопасность»."""

    provider: str
    title: str
    # Почта на момент привязки: показывается, чтобы читатель понимал, какой
    # именно профиль подключён. Для входа не используется.
    email: str | None = None
    linked_at: datetime
