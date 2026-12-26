"""Загрузка файлов в S3-совместимое хранилище.

Креды приходят из окружения: отдельный сервис хранилища проект не поднимает.
"""

import base64
import secrets
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime
from types import TracebackType
from typing import Any, Final, Self

import aioboto3
from fastapi import UploadFile

from app.core.config import settings
from app.core.errors import ConflictError, ContentRejectedError, PayloadTooLargeError
from app.core.logging import get_logger
from app.shared.moderation import ContentGuard
from app.shared.usertext import normalize_user_text

log = get_logger(__name__)

MAX_UPLOAD_BYTES: Final = 25 * 1024 * 1024

# Аватар — отдельный, гораздо более узкий случай. Картинка показывается
# кружком в 84 пикселя рядом с каждым комментарием: двадцать пять мегабайт
# здесь не нужны никому, кроме того, кто решит хранить у нас свой архив.
# Обрезка и сжатие делаются в браузере до отправки, поэтому потолок узкий
# намеренно — он же отсекает попытку прислать исходник с камеры мимо формы.
AVATAR_MAX_BYTES: Final = 2 * 1024 * 1024
# Только растровые форматы, и только те, которые умеет посмотреть гардрейл.
# SVG в этом списке нет и быть не может: это исполняемая разметка, а аватар
# показывается на страницах, где есть чужие комментарии.
AVATAR_CONTENT_TYPES: Final[frozenset[str]] = frozenset(
    {"image/png", "image/jpeg", "image/webp"},
)

# Размер куска при чтении тела. Файл читается по частям и обрывается на
# превышении: считывать тело целиком в память и только потом сравнивать с
# потолком — значит проверять уже после того, как вред нанесён.
CHUNK_BYTES: Final = 256 * 1024
ALLOWED_CONTENT_TYPES: Final[frozenset[str]] = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/webp",
        "image/avif",
        "image/gif",
        "image/svg+xml",
        "application/pdf",
        "text/csv",
        "text/plain",
        "application/json",
        "application/x-ipynb+json",
    },
)
_EXTENSIONS: Final[dict[str, str]] = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/avif": "avif",
    "image/gif": "gif",
    "image/svg+xml": "svg",
    "application/pdf": "pdf",
    "text/csv": "csv",
    "text/plain": "txt",
    "application/json": "json",
    "application/x-ipynb+json": "ipynb",
}


# Что гардрейл в состоянии посмотреть. Растровую картинку он видит глазами,
# текстовый файл читает как текст. Остальное — pdf, ipynb и svg — он не
# разбирает, и от читателя такие файлы не принимаются: непроверяемое вложение
# на публичном CDN ничем не лучше непроверенного комментария. У svg причина
# вторая и более веская — это исполняемая разметка.
_VIEWABLE_IMAGE_TYPES: Final[frozenset[str]] = frozenset(
    {"image/png", "image/jpeg", "image/webp", "image/gif"},
)
_READABLE_TEXT_TYPES: Final[frozenset[str]] = frozenset(
    {"text/plain", "text/csv", "application/json"},
)

# Сигнатуры форматов, которые обязаны совпадать с объявленным типом.
#
# Тип файла до сих пор брался из запроса и никем не проверялся: клиент мог
# прислать любые байты, объявив их `image/png`, и они уезжали в хранилище с
# этим Content-Type. Гардрейл такое иногда ловил, а иногда отвечал
# `checked=False` — и тогда файл проходил. Проверка формата не должна зависеть
# от доступности внешней модели.
#
# Растровые форматы проверяются по сигнатуре; текстовые (csv, json, txt) её не
# имеют по определению и проверяются разбором на своём уровне. PDF и ipynb
# от читателя не принимаются вовсе, а от редакции принимаются осознанно.
_MAGIC: Final[dict[str, tuple[bytes, ...]]] = {
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "application/pdf": (b"%PDF-",),
}
# У WebP и AVIF сигнатура составная: контейнер RIFF/ISO-BMFF, а формат
# указан четырьмя байтами со смещением.
_MAGIC_AT: Final[dict[str, tuple[int, bytes]]] = {
    "image/webp": (8, b"WEBP"),
    "image/avif": (4, b"ftyp"),
}
# Сколько байт достаточно, чтобы увидеть любую из сигнатур выше.
_MAGIC_WINDOW: Final = 16


def _format_matches(data: bytes, content_type: str) -> bool:
    """Совпадают ли байты файла с объявленным типом."""
    head = data[:_MAGIC_WINDOW]
    if content_type in _MAGIC:
        return head.startswith(_MAGIC[content_type])
    if content_type in _MAGIC_AT:
        offset, marker = _MAGIC_AT[content_type]
        return head[offset : offset + len(marker)] == marker
    if content_type == "image/svg+xml":
        # SVG — это XML, а не бинарный формат: сигнатуры у него нет, но и
        # произвольные байты им быть не могут.
        return b"<svg" in data[:1024].lower() or data[:5].lstrip().startswith(b"<?xml")
    return True


async def read_bounded(file: UploadFile, limit: int) -> bytes:
    """Читает файл по частям и обрывается на превышении потолка."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise PayloadTooLargeError(
                f"Файл больше {limit // 1024 // 1024} МБ",
                code="file_too_large",
            )
        chunks.append(chunk)
    return b"".join(chunks)


class _S3Pool:
    """Один клиент S3 на процесс.

    Прежде клиент создавался на каждую загрузку: botocore разбирает описание
    сервиса из JSON — это порядка сотни миллисекунд, — и следом идёт новое
    рукопожатие TLS. Рядом, в гардрейле контента, эта же задача решена общим
    клиентом; здесь то же решение.
    """

    def __init__(self) -> None:
        self._session = aioboto3.Session()
        self._manager: AbstractAsyncContextManager[Any] | None = None
        self._client: Any = None

    async def client(self) -> Any:
        """Возвращает готовый клиент, создавая его при первом обращении."""
        if self._client is None:
            if settings.s3_access_key is None or settings.s3_secret_key is None:
                raise ConflictError("Хранилище не настроено", code="storage_not_configured")
            self._manager = self._session.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url,
                region_name=settings.s3_region,
                aws_access_key_id=settings.s3_access_key.get_secret_value(),
                aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
            )
            self._client = await self._manager.__aenter__()
        return self._client

    async def aclose(self) -> None:
        """Закрывает клиент при остановке приложения."""
        if self._manager is not None:
            await self._manager.__aexit__(None, None, None)
        self._manager = None
        self._client = None

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()


_pool = _S3Pool()


async def close_storage_client() -> None:
    """Освобождает общий клиент хранилища."""
    await _pool.aclose()


async def storage_client() -> Any:
    """Общий клиент S3 процесса — для слайсов со своей корзиной (`payments`)."""
    return await _pool.client()


def public_url(key: str) -> str:
    """Публичный адрес объекта в хранилище."""
    return f"{settings.s3_public_base_url}/{key}"


async def put_artifact(key: str, data: bytes, content_type: str) -> None:
    """Кладёт в хранилище файл, собранный самой системой.

    Мимо проверок и модерации — и это не послабление, а разница в источнике.
    Всё остальное в этом модуле принимает файл от человека: тип объявлен
    клиентом, содержимое неизвестно, и каждая проверка отвечает на вопрос «не
    подсунули ли нам не то». Здесь файл собран кодом из текста, который
    редакция уже опубликовала, ключ задан кодом же, а имени от пользователя в
    нём нет ни байта. Проверять тут нечего, кроме собственной работы.

    Ключ передаётся, а не выводится: озвучка адресуется отпечатком своего
    содержимого, и случайное имя лишило бы её этого свойства.
    """
    client = await _pool.client()
    await client.put_object(
        Bucket=settings.s3_bucket,
        Key=key,
        Body=data,
        ContentType=content_type,
        # Адрес содержит отпечаток содержимого, поэтому файл по нему никогда
        # не меняется: правка текста даёт другой отпечаток и другой адрес.
        CacheControl="public, max-age=31536000, immutable",
        Metadata={"x-content-type-options": "nosniff"},
    )
    log.info("artifact_uploaded", key=key, size=len(data), content_type=content_type)


async def get_artifact(key: str) -> bytes | None:
    """Читает файл из хранилища; None — его там нет.

    Нужно пересборке озвучки: неизменившиеся предложения вырезаются из
    прошлого файла байтовыми срезами, и ради этого он скачивается целиком —
    один раз вместо повторного синтеза каждой фразы.
    """
    client = await _pool.client()
    try:
        response = await client.get_object(Bucket=settings.s3_bucket, Key=key)
    except client.exceptions.NoSuchKey:
        return None
    async with response["Body"] as stream:
        data: bytes = await stream.read()
    return data


class MediaService:
    """Кладёт файлы в объектное хранилище и отдаёт публичные ссылки."""

    def __init__(self, guard: ContentGuard | None = None) -> None:
        self._guard = guard or ContentGuard()

    @staticmethod
    def _validate(data: bytes, content_type: str) -> None:
        """Отсекает неподходящий тип, несовпадающий формат и слишком большой файл.

        Тип берётся из запроса, то есть от клиента, и сам по себе не значит
        ничего. Раньше на этом проверка формата и заканчивалась: байты чего
        угодно, объявленные `image/png`, доезжали до хранилища и получали там
        этот же Content-Type. Единственной преградой был гардрейл — внешняя
        модель, которая на непонятном ей файле отвечает «не проверено», и
        файл проходил.
        """
        if content_type not in ALLOWED_CONTENT_TYPES:
            raise ConflictError(f"Тип файла {content_type} не поддерживается", code="bad_type")
        if len(data) > MAX_UPLOAD_BYTES:
            raise PayloadTooLargeError(
                f"Файл больше {MAX_UPLOAD_BYTES // 1024 // 1024} МБ",
                code="file_too_large",
            )
        if not _format_matches(data, content_type):
            raise ConflictError(
                f"Содержимое файла не похоже на {content_type}",
                code="format_mismatch",
            )

    @staticmethod
    def build_key(prefix: str, content_type: str) -> str:
        """Ключ вида prefix/2026/08/случайное_имя.ext — без имени от пользователя."""
        now = datetime.now(UTC)
        extension = _EXTENSIONS.get(content_type, "bin")
        return f"{prefix}/{now:%Y/%m}/{secrets.token_urlsafe(16)}.{extension}"

    def public_url(self, key: str) -> str:
        """Публичный адрес объекта."""
        return f"{settings.s3_public_base_url}/{key}"

    async def screen(self, data: bytes, content_type: str) -> None:
        """Проверяет вложение читателя и отклоняет то, что нельзя показывать.

        Проверка идёт до записи в хранилище: файл, попавший на CDN, уже имеет
        публичный адрес, и удалять его пришлось бы задним числом — по этому
        адресу его успели бы раздать.
        """
        if content_type in _VIEWABLE_IMAGE_TYPES:
            if len(data) > settings.moderation_max_image_bytes:
                raise ContentRejectedError(
                    "Картинка слишком большая для проверки — уменьшите её",
                    code="image_too_large_to_check",
                )
            encoded = base64.b64encode(data).decode()
            verdict = await self._guard.inspect("", [f"data:{content_type};base64,{encoded}"])
        elif content_type in _READABLE_TEXT_TYPES:
            verdict = await self._guard.inspect(
                normalize_user_text(data.decode("utf-8", errors="replace")),
            )
        else:
            raise ContentRejectedError(
                f"Файлы {content_type} к комментариям не принимаются: "
                "их содержимое невозможно проверить",
                code="unverifiable_media",
            )

        if verdict.blocked:
            log.info("media_rejected", content_type=content_type, reason=verdict.reason)
            raise ContentRejectedError(f"Файл не принят: {verdict.reason}")
        if not verdict.checked:
            log.warning("media_unchecked", content_type=content_type)

    async def upload(
        self,
        data: bytes,
        content_type: str,
        prefix: str = "uploads",
        *,
        trusted: bool = False,
    ) -> str:
        """Загружает файл и возвращает его ключ.

        Модерация стоит здесь, а не в эндпоинте: загрузка идёт единственным
        методом, и мимо проверки файл в хранилище не попадёт. `trusted` снимает
        её для редакции — иллюстрации к статьям грузит тот же маршрут.
        """
        self._validate(data, content_type)
        if not trusted:
            await self.screen(data, content_type)

        key = self.build_key(prefix, content_type)
        client = await _pool.client()
        await client.put_object(
            Bucket=settings.s3_bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            CacheControl="public, max-age=31536000, immutable",
            # Вложение показывается, а не исполняется. Для SVG это
            # существенно: это исполняемая разметка, и inline-показ с
            # чужого происхождения — вектор хранимого XSS. Хранилище
            # отдаёт файлы с cdn-домена, куда заголовки прокси сайта не
            # доходят, поэтому заголовок ставится на самом объекте.
            ContentDisposition=("attachment" if content_type == "image/svg+xml" else "inline"),
            # Запрет угадывания типа браузером — тот же смысл, что у
            # `X-Content-Type-Options` на сайте, но заголовки прокси до
            # CDN-домена не доходят, поэтому метка ставится на объекте.
            Metadata={"x-content-type-options": "nosniff"},
        )
        log.info("media_uploaded", key=key, size=len(data), content_type=content_type)
        return key

    async def upload_avatar(self, data: bytes, content_type: str) -> str:
        """Кладёт аватар в свой префикс и возвращает публичный адрес.

        Отдельный метод, а не флаг у общей загрузки: у аватара свой потолок
        размера, свой список форматов и свой префикс, а схема профиля
        принимает адрес только из этого префикса. Без такого разделения
        картинку, загруженную к комментарию, можно было бы объявить аватаром —
        и обойти проверки, которые здесь строже.
        """
        if content_type not in AVATAR_CONTENT_TYPES:
            raise ConflictError(
                "Аватар принимается в PNG, JPEG или WebP",
                code="avatar_bad_type",
            )
        if len(data) > AVATAR_MAX_BYTES:
            raise PayloadTooLargeError(
                f"Аватар больше {AVATAR_MAX_BYTES // 1024 // 1024} МБ",
                code="avatar_too_large",
            )
        key = await self.upload(data, content_type, prefix="avatars")
        return self.public_url(key)

    async def delete(self, key: str) -> None:
        """Удаляет объект из хранилища."""
        if settings.s3_access_key is None or settings.s3_secret_key is None:
            return
        client = await _pool.client()
        await client.delete_object(Bucket=settings.s3_bucket, Key=key)
