"""Приёмник тревог.

Тревоги не было никакой: ни Alertmanager, ни внешней пробы, ни канала
доставки. Пять неисправностей на живом стенде держались незамеченными, потому
что сообщать о них было некому и нечем.
"""

import pytest
from httpx import AsyncClient
from pydantic import SecretStr

from app.core.config import settings
from tests.conftest import OUTBOX

ALERTS = "/alerts"


def _payload(*, severity: str = "critical", status: str = "firing") -> dict[str, object]:
    """Пачка в том виде, в каком её присылает Alertmanager."""
    return {
        "status": status,
        "alerts": [
            {
                "status": status,
                "labels": {"alertname": "ДискПочтиПолон", "severity": severity},
                "annotations": {
                    "summary": "Свободно меньше 10% диска",
                    "description": "База вот-вот перестанет писать.",
                },
            },
        ],
    }


@pytest.fixture(autouse=True)
def _mail_to(monkeypatch: pytest.MonkeyPatch) -> None:
    """Адрес получателя задан: иначе письмо не отправляется по смыслу."""
    monkeypatch.setattr(settings, "alert_email_to", "ops@example.com")
    monkeypatch.setattr(settings, "alert_token", None)


async def test_alert_becomes_a_letter(client: AsyncClient) -> None:
    """Тревога доезжает до человека, а не только до журнала."""
    OUTBOX.clear()

    response = await client.post(ALERTS, json=_payload())

    assert response.status_code == 202
    assert response.json() == {"accepted": 1}
    assert len(OUTBOX) == 1
    assert "ДискПочтиПолон" in OUTBOX[0]["subject"]
    assert "критично" in OUTBOX[0]["subject"]
    assert "Свободно меньше 10% диска" in OUTBOX[0]["text"]


async def test_resolution_is_reported_too(client: AsyncClient) -> None:
    """О восстановлении сообщают: иначе тревога тлеет в голове дежурного."""
    OUTBOX.clear()

    await client.post(ALERTS, json=_payload(status="resolved", severity="warning"))

    assert "ВОССТАНОВЛЕНО" in OUTBOX[0]["subject"]


async def test_empty_batch_sends_nothing(client: AsyncClient) -> None:
    """Пустая пачка не превращается в письмо ни о чём."""
    OUTBOX.clear()

    response = await client.post(ALERTS, json={"status": "firing", "alerts": []})

    assert response.json() == {"accepted": 0}
    assert OUTBOX == []


async def test_receiver_is_closed_by_a_token(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Внутренняя сеть — не аутентификация: та же логика, что у сброса кэша."""
    monkeypatch.setattr(settings, "alert_token", SecretStr("alert-token"))

    denied = await client.post(ALERTS, json=_payload())
    allowed = await client.post(
        ALERTS,
        json=_payload(),
        headers={"Authorization": "Bearer alert-token"},
    )

    assert denied.status_code == 403
    assert allowed.status_code == 202


async def test_receiver_is_not_public(client: AsyncClient) -> None:
    """Приёмник не значится в схеме API: он служебный."""
    settings_snapshot = settings.environment
    assert settings_snapshot is not None
    # Схема закрыта в проде целиком, поэтому проверяется только то, что
    # маршрут помечен служебным и не попадает в публичное описание.
    from app.core.alerts import router  # noqa: PLC0415 — только для теста

    assert all(route.include_in_schema is False for route in router.routes)  # type: ignore[attr-defined]
