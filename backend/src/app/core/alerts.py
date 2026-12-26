"""Приёмник тревог Alertmanager.

Письмо отправляет само приложение. SMTP уже настроен, покрыт тестами и умеет
писать по-русски: заводить ради тревоги вторую конфигурацию того же
поставщика — значит завести вторую вещь, которая однажды сломается молча.
"""

from datetime import UTC, datetime
from typing import Annotated, Final, Literal

from fastapi import APIRouter, Header
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.errors import PermissionDeniedError
from app.core.logging import get_logger
from app.core.mail import deliver

log = get_logger(__name__)

router = APIRouter(prefix="/alerts", tags=["service"], include_in_schema=False)

# Сколько тревог из одной пачки попадает в письмо. Больше — не читают.
MAX_LISTED: Final = 20


class Alert(BaseModel):
    """Одна тревога в том виде, в каком её присылает Alertmanager."""

    status: Literal["firing", "resolved"] = "firing"
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    startsAt: str | None = None  # noqa: N815 — имя поля задано Alertmanager

    @property
    def name(self) -> str:
        """Имя правила."""
        return self.labels.get("alertname", "без имени")

    @property
    def severity(self) -> str:
        """Важность: critical или warning."""
        return self.labels.get("severity", "unknown")

    def as_line(self) -> str:
        """Одна строка письма."""
        summary = self.annotations.get("summary", "")
        detail = self.annotations.get("description", "")
        mark = "🔴" if self.severity == "critical" else "🟡"
        if self.status == "resolved":
            mark = "🟢"
        tail = f"\n    {detail}" if detail else ""
        return f"{mark} [{self.severity}] {self.name}: {summary}{tail}"


class Notification(BaseModel):
    """Пачка тревог из Alertmanager."""

    status: Literal["firing", "resolved"] = "firing"
    alerts: list[Alert] = Field(default_factory=list)


def _authorize(authorization: str | None) -> None:
    """Проверяет токен приёмника.

    Снаружи адрес не проксируется — в конфигурации Caddy его нет, — но
    внутренняя сеть не аутентификация: та же логика, что у ручки сброса кэша.
    """
    expected = settings.alert_token
    if expected is None:
        return
    if authorization != f"Bearer {expected.get_secret_value()}":
        raise PermissionDeniedError("Приёмник тревог закрыт токеном", code="alerts_forbidden")


@router.post("", status_code=202, summary="Принять тревогу")
async def receive(
    payload: Notification,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, int]:
    """Принимает пачку тревог и отправляет её письмом."""
    _authorize(authorization)

    if not payload.alerts:
        return {"accepted": 0}

    critical = sum(1 for item in payload.alerts if item.severity == "critical")
    for item in payload.alerts:
        log.warning(
            "alert",
            alert=item.name,
            severity=item.severity,
            state=item.status,
            summary=item.annotations.get("summary", ""),
        )

    if settings.alert_email_to:
        await deliver(
            to=settings.alert_email_to,
            subject=_subject(payload, critical),
            text=_body(payload),
            html=f'<pre style="font:14px/1.6 ui-monospace,monospace">{_body(payload)}</pre>',
        )

    return {"accepted": len(payload.alerts)}


def _subject(payload: Notification, critical: int) -> str:
    """Тема письма: состояние, важность и число тревог."""
    head = "ВОССТАНОВЛЕНО" if payload.status == "resolved" else "ТРЕВОГА"
    mark = " · критично" if critical else ""
    return f"[{settings.project_name}] {head}{mark}: {payload.alerts[0].name}"


def _body(payload: Notification) -> str:
    """Тело письма: перечень тревог и время."""
    lines = [item.as_line() for item in payload.alerts[:MAX_LISTED]]
    if len(payload.alerts) > MAX_LISTED:
        lines.append(f"… и ещё {len(payload.alerts) - MAX_LISTED}")
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    return "\n".join([*lines, "", f"Окружение: {settings.environment}", f"Время: {stamp}"])
