"""Аудит озвучки: проверка того, что записалось именно то, что отправляли.

Синтез — единственный шаг конвейера, результат которого нечем проверить
глазами. Разбор Markdown виден в разметке, сегментация видна в номерах, а
дефект речи слышен только тому, кто прослушал статью целиком, — то есть
никому. Часовое руководство уезжает на сайт, и пропавшая первая буква фразы,
прочитанное вслух служебное указание или оборванная на середине мысль живут
там до первой жалобы.

Проверка идёт в два круга, и деление между ними не про экономию, а про то,
что вообще можно узнать без модели.

Первый круг — арифметика над отсчётами: пустой ответ, немой ответ, длина не по
тексту, звук с первого отсчёта на полной громкости. Он ничего не стоит,
поэтому проходит по всем кускам, и ловит ровно те дефекты, которые видны в
форме сигнала.

Границы длины не заданы числом. Скорость чтения зависит от голоса, языка и
знаков препинания, а константа, подобранная под русский, объявила бы половину
английской статьи испорченной. Поэтому норма берётся из самой статьи:
считается медианная скорость по её же кускам, и подозрительным считается
отклонение от неё. Абсолютные границы остаются, но широкие — они страхуют от
случая, когда испорчены все куски сразу и медиана испорчена вместе с ними.

Второй круг — судья: мультимодальная модель слушает кусок и записывает, что
услышала, а расшифровка сверяется с исходной фразой. Он ловит подмену слова и
зачитанное вслух указание — то, что в форме сигнала неотличимо от нормальной
речи. Слушает он подозрительное по первому кругу, первый кусок статьи всегда
и случайную выборку остальных: дефект синтеза редко бывает единичным, и
выборки хватает, чтобы его заметить.
"""

import asyncio
import base64
import re
import secrets
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from statistics import median
from typing import Any, Final

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.features.audio import audio_io

log = get_logger(__name__)

#: Во сколько раз кусок может отличаться от медианной скорости статьи.
_DEVIATION: Final = 2.2
#: Абсолютные границы скорости, знаков в секунду. Широкие намеренно: они
#: страхуют от порчи всей статьи разом, а не заменяют относительную проверку.
_MIN_CHARS_PER_SECOND: Final = 3.0
_MAX_CHARS_PER_SECOND: Final = 45.0
#: Ниже этого уровня кусок считается немым.
_SILENCE_FLOOR: Final = 0.002
#: Окно в начале куска и доля общей громкости, выше которой начало срезано.
_HEAD_WINDOW_MS: Final = 30
_HEAD_RATIO: Final = 0.55
#: Короткие куски по скорости не судятся: у фразы в два слова разброс
#: длительности естественно больше, чем у абзаца.
_MIN_JUDGED_CHARS: Final = 24
#: Сколько кусков судья слушает одновременно.
_JUDGE_CONCURRENCY: Final = 4
_JUDGE_TIMEOUT: Final = httpx.Timeout(120.0, connect=10.0, read=90.0)

_PUNCTUATION_RE: Final = re.compile(r"[^\w\s]", re.UNICODE)
_SPACES_RE: Final = re.compile(r"\s+")

#: Источник случайности для выборки: криптографический, как и всё прочее
#: случайное в проекте. Предсказуемая выборка — это выборка, которую можно
#: обойти, и одинаковая от прогона к прогону.
_RANDOM: Final = secrets.SystemRandom()

_PROMPT: Final = (
    "Это фрагмент аудиокниги. Запиши дословно то, что произносит голос, "
    "без пояснений, без кавычек и без комментариев. "
    "Если голос молчит, ответь одним словом: ТИШИНА."
)


@dataclass(frozen=True, slots=True)
class Piece:
    """Кусок, отданный на проверку: текст и то, как он записан."""

    ordinal: int
    text: str
    pcm: bytes
    mp3: bytes


@dataclass(frozen=True, slots=True)
class Finding:
    """Замечание к одному куску."""

    ordinal: int
    kind: str
    detail: str
    similarity: float | None = None

    def as_dict(self) -> dict[str, Any]:
        """Представление для отчёта в JSONB."""
        row: dict[str, Any] = {"ordinal": self.ordinal, "kind": self.kind, "detail": self.detail}
        if self.similarity is not None:
            row["similarity"] = round(self.similarity, 3)
        return row


@dataclass(frozen=True, slots=True)
class Verdict:
    """Итог аудита дорожки."""

    passed: bool
    score: float
    findings: list[Finding] = field(default_factory=list)
    listened: int = 0
    transcribed: int = 0

    def as_report(self) -> dict[str, Any]:
        """Отчёт для хранения: по нему отказ читается, а не перезапускается."""
        return {
            "passed": self.passed,
            "score": round(self.score, 4),
            "listened": self.listened,
            "transcribed": self.transcribed,
            "findings": [finding.as_dict() for finding in self.findings],
        }


def normalize(text: str) -> str:
    """Приводит текст к виду, в котором его можно сравнивать с расшифровкой.

    Знаки препинания, регистр и «ё» распознаванию не принадлежат: модель
    ставит запятые по своему разумению и пишет «еще» вместо «ещё». Сравнивать
    по ним значило бы браковать исправную озвучку.
    """
    lowered = text.lower().replace("ё", "е").replace("—", " ").replace("–", " ")
    return _SPACES_RE.sub(" ", _PUNCTUATION_RE.sub(" ", lowered)).strip()


def similarity(spoken: str, expected: str) -> float:
    """Близость расшифровки к исходной фразе, 0.0-1.0."""
    left, right = normalize(spoken), normalize(expected)
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()


def _rate(piece: Piece) -> float | None:
    """Скорость чтения куска, знаков в секунду."""
    duration = audio_io.duration_ms(piece.pcm)
    if duration <= 0 or len(piece.text) < _MIN_JUDGED_CHARS:
        return None
    return len(piece.text) * 1000 / duration


def screen(pieces: list[Piece]) -> list[Finding]:
    """Первый круг: что видно в форме сигнала, без единого обращения к модели."""
    findings: list[Finding] = []
    rates = [rate for piece in pieces if (rate := _rate(piece)) is not None]
    typical = median(rates) if rates else None

    for piece in pieces:
        if not piece.pcm:
            findings.append(Finding(piece.ordinal, "empty", "синтезатор вернул пустой звук"))
            continue

        level = audio_io.loudness(piece.pcm)
        if level < _SILENCE_FLOOR:
            findings.append(Finding(piece.ordinal, "silent", f"уровень {level:.5f}"))
            continue

        head = audio_io.head_loudness(piece.pcm, _HEAD_WINDOW_MS)
        if head > level * _HEAD_RATIO:
            findings.append(
                Finding(
                    piece.ordinal,
                    "head_clipped",
                    f"звук с первого отсчёта: {head:.4f} против {level:.4f} по куску",
                ),
            )

        rate = _rate(piece)
        if rate is None:
            continue
        if rate < _MIN_CHARS_PER_SECOND or rate > _MAX_CHARS_PER_SECOND:
            findings.append(Finding(piece.ordinal, "rate_absurd", f"{rate:.1f} знака в секунду"))
        elif typical is not None and (rate > typical * _DEVIATION or rate * _DEVIATION < typical):
            findings.append(
                Finding(
                    piece.ordinal,
                    "rate_off",
                    f"{rate:.1f} знака в секунду против {typical:.1f} по статье",
                ),
            )
    return findings


def _sampled(pieces: list[Piece], suspicious: set[int]) -> list[Piece]:
    """Кого слушает судья: подозрительных, первого и случайную выборку.

    Первый кусок слушается всегда. Если указание о манере чтения зачитывается
    вслух вместо того, чтобы менять интонацию, это слышно именно в нём — и,
    раз услышав, дальше можно не проверять: испорчены будут все.

    Выборка берётся по всей статье сразу, а не набирается проходом с начала до
    заполнения квоты. Проход давал бы перекос к первым абзацам, а синтез
    портится обычно в хвосте: к концу длинного материала провайдер упирается в
    пределы частоты, отвечает обрывками и повторяет куски. Именно там и надо
    слушать.
    """
    share = max(0.0, min(1.0, settings.audio_judge_sample_rate))
    chosen = set(suspicious)
    if pieces:
        chosen.add(pieces[0].ordinal)
    spare = [piece for piece in pieces if piece.ordinal not in chosen]
    quota = min(len(spare), round(len(pieces) * share))
    if quota > 0:
        chosen.update(item.ordinal for item in _RANDOM.sample(spare, quota))
    return [piece for piece in pieces if piece.ordinal in chosen]


class AudioJudge:
    """Мультимодальная модель, слушающая куски и записывающая услышанное."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def transcribe(self, mp3: bytes) -> str | None:
        """Расшифровка куска; None — судья не ответил."""
        key = settings.openrouter_api_key
        if key is None:
            return None

        payload = {
            "model": settings.audio_judge_model,
            "temperature": 0.0,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": _PROMPT},
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": base64.b64encode(mp3).decode(),
                                "format": "mp3",
                            },
                        },
                    ],
                },
            ],
        }
        owned = self._client is None
        client = self._client or httpx.AsyncClient(timeout=_JUDGE_TIMEOUT)
        try:
            response = await client.post(
                f"{settings.openrouter_base_url}/chat/completions",
                json=payload,
                headers={
                    "Authorization": f"Bearer {key.get_secret_value()}",
                    "HTTP-Referer": settings.site_url,
                    "X-Title": settings.project_name,
                },
            )
            response.raise_for_status()
            body: dict[str, Any] = response.json()
        except httpx.HTTPError as exc:
            log.warning("audio_judge_failed", error=str(exc))
            return None
        finally:
            if owned:
                await client.aclose()

        choices = body.get("choices") or []
        if not choices:
            return None
        return str((choices[0].get("message") or {}).get("content") or "")


async def _listen(judge: AudioJudge, piece: Piece, gate: asyncio.Semaphore) -> Finding | None:
    """Слушает один кусок и сверяет услышанное с отправленным."""
    async with gate:
        heard = await judge.transcribe(piece.mp3)
    if heard is None:
        # Недоступность судьи — не брак озвучки. Отказ по ней означал бы, что
        # временный сбой стороннего сервиса снимает статью с публикации.
        return None
    score = similarity(heard, piece.text)
    if score >= settings.audio_judge_min_similarity:
        return None
    return Finding(
        piece.ordinal,
        "mismatch",
        f"услышано: «{' '.join(heard.split())[:160]}»",
        similarity=score,
    )


async def audit(
    pieces: list[Piece],
    judge: AudioJudge | None = None,
    *,
    suspect_all: bool = False,
) -> Verdict:
    """Проверяет куски и выносит решение об их пригодности.

    Решение принимается по доле испорченных кусков, а не по их наличию: одна
    не так расслышанная фамилия в часовом руководстве — повод посмотреть
    отчёт, а не отменять озвучку. Порог задаётся настройкой и по умолчанию
    близок к нулю.

    `suspect_all` включается на повторных кругах. Пришедшие туда куски уже
    один раз не прошли проверку, и выборка среди них бессмысленна: слушать
    надо каждый, иначе переозвученное уйдёт в файл непроверенным.
    """
    if not pieces:
        return Verdict(passed=False, score=0.0, findings=[Finding(0, "empty", "нет кусков")])

    findings = screen(pieces)
    suspicious = {finding.ordinal for finding in findings}
    if suspect_all:
        suspicious |= {piece.ordinal for piece in pieces}
    heard_by = judge or AudioJudge()
    listened = _sampled(pieces, suspicious)

    gate = asyncio.Semaphore(_JUDGE_CONCURRENCY)
    verdicts = await asyncio.gather(*(_listen(heard_by, piece, gate) for piece in listened))
    mismatches = [verdict for verdict in verdicts if verdict is not None]
    findings.extend(mismatches)

    broken = {finding.ordinal for finding in findings}
    score = 1.0 - len(broken) / len(pieces)
    return Verdict(
        passed=len(broken) <= len(pieces) * settings.audio_audit_max_failures,
        score=score,
        findings=sorted(findings, key=lambda item: (item.ordinal, item.kind)),
        listened=len(listened),
        transcribed=len(listened) - len(mismatches),
    )
