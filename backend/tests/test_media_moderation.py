"""Модерация вложений: картинка проверяется до попадания в хранилище."""

import struct
import zlib

import pytest

from app.core.config import settings
from app.core.errors import ConflictError, ContentRejectedError
from app.features.media.service import MediaService
from app.shared.moderation import GuardVerdict
from tests.moderation_fakes import ALLOWS, UNAVAILABLE, StubGuard

# Для картинки причина своя: словарь категорий проверяется в тестах гардрейла.
BLOCKS = GuardVerdict(
    allowed=False,
    categories=("Sexual",),
    reason="материалы сексуального характера",
)


def png(width: int = 4, height: int = 4) -> bytes:
    """Настоящий PNG: модерация должна получать файл, а не строку-заглушку."""
    raw = b"".join(b"\x00" + b"\xc8\x1e\x1e" * width for _ in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


async def test_clean_picture_passes() -> None:
    guard = StubGuard(ALLOWS)

    await MediaService(guard).screen(png(), "image/png")

    assert guard.calls == 1


async def test_picture_is_sent_to_the_model_inline() -> None:
    """Файла в хранилище ещё нет, поэтому картинка уходит прямо в запросе."""
    guard = StubGuard(ALLOWS)

    await MediaService(guard).screen(png(), "image/png")

    assert guard.seen_images[0].startswith("data:image/png;base64,")


async def test_forbidden_picture_is_refused() -> None:
    with pytest.raises(ContentRejectedError, match="сексуального"):
        await MediaService(StubGuard(BLOCKS)).screen(png(), "image/png")


async def test_text_attachment_is_read_as_text() -> None:
    guard = StubGuard(ALLOWS)

    await MediaService(guard).screen("оскорбление в файле".encode(), "text/plain")

    assert guard.seen_text == "оскорбление в файле"
    assert guard.seen_images == []


async def test_forbidden_text_attachment_is_refused() -> None:
    with pytest.raises(ContentRejectedError):
        await MediaService(StubGuard(BLOCKS)).screen(b"text", "text/csv")


@pytest.mark.parametrize(
    "content_type",
    ["application/pdf", "image/svg+xml", "application/x-ipynb+json"],
)
async def test_unverifiable_attachments_are_refused(content_type: str) -> None:
    """Файл, который модель не прочитает, от читателя не принимается.

    Пропустить его значило бы положить на публичный CDN содержимое, которого
    никто не видел; у svg причина ещё и в том, что это исполняемая разметка.
    """
    with pytest.raises(ContentRejectedError, match="невозможно проверить"):
        await MediaService(StubGuard(ALLOWS)).screen(b"...", content_type)


async def test_picture_too_large_to_check_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "moderation_max_image_bytes", 10)

    with pytest.raises(ContentRejectedError, match="слишком большая"):
        await MediaService(StubGuard(ALLOWS)).screen(png(64, 64), "image/png")


async def test_unchecked_picture_is_not_refused() -> None:
    """Недоступная модель не должна ломать загрузку иллюстраций.

    Опубликовать такую картинку всё равно можно только вместе с комментарием,
    а он до одобрения модератором никому не показывается.
    """
    await MediaService(StubGuard(UNAVAILABLE)).screen(png(), "image/png")


async def test_reader_upload_is_screened_before_storage() -> None:
    """Проверка стоит в самом методе загрузки — мимо неё файл не пройдёт."""
    guard = StubGuard(BLOCKS)

    with pytest.raises(ContentRejectedError):
        await MediaService(guard).upload(png(), "image/png")

    assert guard.calls == 1


async def test_editorial_upload_skips_moderation() -> None:
    """Редакция грузит иллюстрации к статьям тем же маршрутом.

    Загрузка дойдёт до хранилища и упрётся в ненастроенные ключи — важно, что
    до этого места она добралась, ни разу не спросив модель.
    """
    guard = StubGuard(BLOCKS)

    with pytest.raises(ConflictError, match="Хранилище"):
        await MediaService(guard).upload(png(), "image/png", trusted=True)

    assert guard.calls == 0


# --- Формат файла против объявленного типа ---
#
# Тип приходит из запроса и сам по себе не значит ничего. Раньше на этом
# проверка заканчивалась, и единственной преградой был внешний гардрейл,
# который на непонятном файле отвечает «не проверено» и пропускает его.


@pytest.mark.parametrize(
    ("data", "content_type"),
    [
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * 32, "image/png"),
        (b"\xff\xd8\xff\xe0" + b"\x00" * 32, "image/jpeg"),
        (b"GIF89a" + b"\x00" * 32, "image/gif"),
        (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"),
        (b"\x00\x00\x00 ftypavif" + b"\x00" * 16, "image/avif"),
        (b"%PDF-1.7\n", "application/pdf"),
        (b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"/>', "image/svg+xml"),
        (b"a,b,c\n1,2,3\n", "text/csv"),
        (b'{"cells": []}', "application/json"),
    ],
)
def test_real_format_is_accepted(data: bytes, content_type: str) -> None:
    """Настоящий файл своего формата проходит проверку."""
    MediaService._validate(data, content_type)


@pytest.mark.parametrize(
    ("data", "content_type"),
    [
        (b"<html><script>alert(1)</script></html>", "image/png"),
        (b'<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>', "image/png"),
        (b"MZ\x90\x00" + b"\x00" * 32, "image/jpeg"),
        (b"#!/bin/sh\nrm -rf /\n", "image/gif"),
        (b"%PDF-1.7\n", "image/webp"),
        (b"not a pdf at all", "application/pdf"),
    ],
)
def test_declared_type_must_match_bytes(data: bytes, content_type: str) -> None:
    """Чужие байты под видом картинки до хранилища не доезжают.

    Без этой проверки исполняемая разметка уезжала на публичный CDN с
    объявленным Content-Type картинки, и единственным, что могло её
    остановить, была доступность внешней модели.
    """
    with pytest.raises(ConflictError) as error:
        MediaService._validate(data, content_type)
    assert error.value.code == "format_mismatch"


def test_unsupported_type_is_rejected_before_format() -> None:
    """Тип вне белого списка отклоняется независимо от содержимого."""
    with pytest.raises(ConflictError) as error:
        MediaService._validate(b"<html/>", "text/html")
    assert error.value.code == "bad_type"
