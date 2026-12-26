"""Файл ключа IndexNow в корне домена: `/<ключ>.txt` с самим ключом внутри.

Протокол подтверждает владение доменом тем, что по адресу из `keyLocation`
лежит ровно этот ключ. Отдаётся файл только там, где разрешена отправка
(T-02, G-01): тестовый стенд, получивший тот же `.env`, ключ не показывает и
отвечает 404 — подтверждать владение доменом с непродакшена нечем и незачем.

Ключ при этом не секрет в строгом смысле: он и так публичен на боевом хосте.
Хранится он в `.env` и `SecretStr`, чтобы не попадать в логи и дампы
настроек, а не потому, что его утечка что-то открывает.
"""

from typing import Final

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import PlainTextResponse

from app.features.seo.indexnow.guard import refusal

_KEY_CACHE: Final = "public, max-age=86400"
# Машинные форматы отвечают и на HEAD: краулеры спрашивают им «есть ли файл».
_READ: Final = ["GET", "HEAD"]


def key_file_router(key: str) -> APIRouter:
    """Маршрут файла ключа; разрешение проверяется на каждый запрос."""
    router = APIRouter(tags=["seo"])

    @router.api_route(
        f"/{key}.txt",
        methods=_READ,
        response_class=PlainTextResponse,
        summary="Ключ IndexNow",
    )
    async def indexnow_key_file() -> PlainTextResponse:
        """Подтверждает владение доменом для IndexNow — только на боевом хосте."""
        if refusal() is not None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
        return PlainTextResponse(key, headers={"Cache-Control": _KEY_CACHE})

    return router
