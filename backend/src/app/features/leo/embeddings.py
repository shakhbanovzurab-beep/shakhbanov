"""Векторы и переупорядочивание через OpenRouter: эмбеддинги текста и rerank кандидатов.

Ими пользуются поиск и новости; вызовов модели с потоком и инструментами здесь
нет — они в `llm.py`.
"""

from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.features.leo.llm import REQUEST_TIMEOUT_SECONDS, LLMUnavailableError

log = get_logger(__name__)


@dataclass(slots=True)
class RerankHit:
    """Результат переранжирования: позиция в исходном списке и её оценка."""

    index: int
    score: float


class EmbeddingClient:
    """Эмбеддинги через OpenRouter.

    Векторы нужны семантическому поиску и item-башне рекомендателя, поэтому
    модель задаётся настройкой: сменить её можно без правок кода.
    """

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client
        #: Во что обошлись векторы этого клиента — по ответу провайдера.
        #: Новостная машина складывает это в дневной предел расхода.
        self.spent_usd: float = 0.0

    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        """Возвращает векторы в порядке переданных текстов."""
        if not texts:
            return []
        if settings.openrouter_api_key is None:
            raise LLMUnavailableError("Ключ OpenRouter не настроен", code="llm_not_configured")

        payload = {
            "model": model or settings.leo_embedding_model,
            "input": texts,
            "usage": {"include": True},
        }
        body = await _post(self._client, "/embeddings", payload)
        self.spent_usd += float((body.get("usage") or {}).get("cost") or 0.0)
        rows = body.get("data") or []
        ordered = sorted(rows, key=lambda item: int(item.get("index", 0)))
        return [[float(value) for value in row.get("embedding", [])] for row in ordered]


class RerankClient:
    """Переранжирование кандидатов через OpenRouter.

    Ставится последним шагом выдачи: ANN-поиск отбирает кандидатов дёшево,
    а реранкер уточняет порядок уже на коротком списке.
    """

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def rerank(
        self,
        query: str,
        documents: list[str],
        *,
        top_n: int | None = None,
        model: str | None = None,
    ) -> list[RerankHit]:
        """Возвращает позиции документов в порядке убывания релевантности."""
        if not documents:
            return []
        if settings.openrouter_api_key is None:
            raise LLMUnavailableError("Ключ OpenRouter не настроен", code="llm_not_configured")

        payload: dict[str, Any] = {
            "model": model or settings.leo_rerank_model,
            "query": query,
            "documents": documents,
        }
        if top_n is not None:
            payload["top_n"] = min(top_n, len(documents))

        body = await _post(self._client, "/rerank", payload)
        rows = body.get("results") or []
        return [
            RerankHit(index=int(row.get("index", 0)), score=float(row.get("relevance_score", 0.0)))
            for row in rows
        ]


async def _post(
    client: httpx.AsyncClient | None,
    path: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Общий запрос к OpenRouter для эмбеддингов и переранжирования."""
    key = settings.openrouter_api_key
    if key is None:
        raise LLMUnavailableError("Ключ OpenRouter не настроен", code="llm_not_configured")

    headers = {
        "Authorization": f"Bearer {key.get_secret_value()}",
        "HTTP-Referer": settings.site_url,
        "X-Title": settings.project_name,
    }
    owned = client is None
    http = client or httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS)
    try:
        response = await http.post(
            f"{settings.openrouter_base_url}{path}",
            json=payload,
            headers=headers,
        )
        response.raise_for_status()
        body: dict[str, Any] = response.json()
    except httpx.HTTPError as exc:
        log.warning("llm_request_failed", path=path, error=str(exc))
        raise LLMUnavailableError("Сервис недоступен, попробуйте позже") from exc
    finally:
        if owned:
            await http.aclose()
    return body
