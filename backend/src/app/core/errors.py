"""Доменные исключения и их отображение в HTTP-ответы."""

from uuid import UUID

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import get_logger

log = get_logger(__name__)


class DomainError(Exception):
    """Базовая ошибка предметной области."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    code: str = "domain_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        # Заголовки ответа, которые несёт сама ошибка. Нужны там, где ответ
        # обязан сказать клиенту не только «нет», но и «когда можно снова»:
        # 429 без Retry-After заставляет вежливый клиент гадать.
        self.headers = headers or {}
        if code is not None:
            self.code = code


class NotFoundError(DomainError):
    """Запрошенный ресурс отсутствует."""

    status_code = status.HTTP_404_NOT_FOUND
    code = "not_found"


class ConflictError(DomainError):
    """Нарушено уникальное ограничение или состояние ресурса."""

    status_code = status.HTTP_409_CONFLICT
    code = "conflict"


class PermissionDeniedError(DomainError):
    """У субъекта нет прав на операцию."""

    status_code = status.HTTP_403_FORBIDDEN
    code = "permission_denied"


class AuthenticationError(DomainError):
    """Невалидные учётные данные или истёкший токен."""

    status_code = status.HTTP_401_UNAUTHORIZED
    code = "unauthenticated"


class ContentRejectedError(DomainError):
    """Контент не прошёл модерацию и опубликован не будет.

    Отдельный код нужен интерфейсу: обычную неудачу отправки он показывает
    нейтрально, а отказ модерации — с причиной, чтобы читатель понимал, что
    исправить, и не отправлял то же самое второй раз.
    """

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "content_rejected"


class TwoFactorRequiredError(DomainError):
    """Первый шаг входа пройден, нужен код второго фактора.

    Не «ошибка» в обиходном смысле, а развилка протокола входа. Отдельный тип
    нужен маршрутизатору: он выпускает короткоживущий challenge-токен и кладёт
    его в cookie, а телу ответа остаётся код `mfa_required`, по которому форма
    показывает поле для шести цифр.
    """

    status_code = status.HTTP_401_UNAUTHORIZED
    code = "mfa_required"

    def __init__(self, user_id: UUID) -> None:
        super().__init__("Введите код из приложения-аутентификатора", code="mfa_required")
        self.user_id = user_id


class RateLimitedError(DomainError):
    """Превышен лимит обращений."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "rate_limited"

    @classmethod
    def after(cls, seconds: int, message: str, *, code: str | None = None) -> "RateLimitedError":
        """Отказ с указанием, через сколько секунд повторять."""
        return cls(message, code=code, headers={"Retry-After": str(max(1, seconds))})


class PayloadTooLargeError(DomainError):
    """Тело запроса или файл больше допустимого."""

    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    code = "payload_too_large"


async def domain_error_handler(_: Request, exc: Exception) -> JSONResponse:
    """Превращает доменную ошибку в предсказуемый JSON-ответ."""
    if not isinstance(exc, DomainError):  # pragma: no cover — защита от неверной регистрации
        raise exc
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
        headers=exc.headers or None,
    )


async def validation_error_handler(_: Request, exc: Exception) -> JSONResponse:
    """Отдаёт ошибку разбора запроса в том же конверте, что и остальные.

    По умолчанию FastAPI отвечает своим `detail` — списком объектов с путём до
    поля. Клиент такой ответ не читает: он ищет `error.message`, не находит и
    показывает читателю «не удалось сохранить» вместо «Telegram: это адрес не
    Telegram». Конверт один на все ошибки, сообщение берётся первое: форма
    показывает его рядом с кнопкой, а не разбирает список.
    """
    if not isinstance(exc, RequestValidationError):  # pragma: no cover — защита регистрации
        raise exc
    problems = exc.errors()
    message = str(problems[0].get("msg", "")) if problems else ""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "error": {
                "code": "validation_error",
                # Приставку добавляет Pydantic вокруг текста валидатора; в
                # интерфейсе она означала бы, что мы показали внутренности.
                "message": message.removeprefix("Value error, ") or "Запрос не прошёл проверку",
            },
        },
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Логирует непредвиденную ошибку и отдаёт нейтральный ответ.

    Трасса пишется здесь и только здесь. Starlette после обработчика
    возбуждает исключение повторно, и uvicorn пишет ту же трассу второй раз:
    одна пятисотка давала семь килобайт лога, а в инциденте таких пятисоток
    тысячи. Логгер uvicorn.error приглушается в `configure_logging`.
    """
    log.error(
        "unhandled_error",
        path=request.url.path,
        method=request.method,
        error=type(exc).__name__,
        exc_info=exc,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": {"code": "internal_error", "message": "Внутренняя ошибка сервера"}},
    )


def register_error_handlers(app: FastAPI) -> None:
    """Регистрирует обработчики на приложении."""
    app.add_exception_handler(DomainError, domain_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)
