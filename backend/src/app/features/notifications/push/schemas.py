"""Схемы push: настройка сервера, подписка устройства и список устройств."""

from datetime import datetime
from typing import Annotated, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.features.notifications.push.crypto import PushKeyError, validate_device_keys
from app.features.notifications.push.sender import MAX_ENDPOINT_LENGTH, is_push_service

# Ключи браузера: точка P-256 в base64url — 87 знаков, секрет — 22.
_KEY_CHARS: Final = 128


class DeviceKeys(BaseModel):
    """Ключи шифрования, выданные браузером."""

    model_config = ConfigDict(extra="ignore")

    p256dh: Annotated[str, Field(min_length=1, max_length=_KEY_CHARS)]
    auth: Annotated[str, Field(min_length=1, max_length=_KEY_CHARS)]

    @model_validator(mode="after")
    def _usable(self) -> "DeviceKeys":
        """Ключи обязаны годиться для шифрования уже сейчас, а не при отправке."""
        try:
            validate_device_keys(self.p256dh, self.auth)
        except PushKeyError as exc:
            raise ValueError(str(exc)) from exc
        return self


class SubscriptionIn(BaseModel):
    """`PushSubscription.toJSON()` браузера — как он есть.

    `expirationTime` принимается и не хранится: браузеры его почти не
    заполняют, а смену подписки всё равно сообщают сервис-воркеру.
    """

    model_config = ConfigDict(extra="ignore")

    endpoint: Annotated[str, Field(min_length=1, max_length=MAX_ENDPOINT_LENGTH)]
    keys: DeviceKeys

    @field_validator("endpoint")
    @classmethod
    def _known_service(cls, value: str) -> str:
        """Адрес — только у настоящей службы доставки (см. `sender`)."""
        if not is_push_service(value):
            message = "Браузер использует неизвестную службу доставки push"
            raise ValueError(message)
        return value


class EndpointIn(BaseModel):
    """Устройство, о котором речь: его адрес подписки.

    Адрес идёт телом POST, а не строкой запроса: строка запроса оседает в
    журналах прокси, а адрес подписки — постоянный идентификатор браузера.
    """

    endpoint: Annotated[str | None, Field(max_length=MAX_ENDPOINT_LENGTH)] = None


class RenewIn(BaseModel):
    """Смена подписки, о которой браузер сообщил сервис-воркеру."""

    old_endpoint: Annotated[str, Field(min_length=1, max_length=MAX_ENDPOINT_LENGTH)]
    subscription: SubscriptionIn


class PushDeviceRead(BaseModel):
    """Устройство в списке кабинета. Адреса подписки здесь нет намеренно."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    device_label: str
    created_at: datetime
    last_success_at: datetime | None = None
    # Отказы подряд: больше нуля — устройство, возможно, уже недоступно.
    failures: int = 0


class PushState(BaseModel):
    """Состояние push у читателя: настроен ли сервер и какие устройства подписаны."""

    enabled: bool
    # Открытый ключ VAPID — `applicationServerKey` подписки.
    public_key: str | None = None
    devices: list[PushDeviceRead] = []
    # Известна ли серверу подписка того браузера, который спрашивает.
    this_device: bool = False
