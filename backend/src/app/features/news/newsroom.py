"""Прогон письма: от решения «писать» до файла черновика.

Здесь сходятся шаги 10–16 конвейера. Порядок один и тот же для каждого
события: собрать пакет, написать по-русски, написать по-английски из того же
пакета, проверить каждое утверждение, выгрузить в каталог черновиков.

**Английская версия не переводится.** Она пишется отдельным вызовом из того же
пакета фактов: перевод новостного текста звучит переводом, заголовок в
англоязычной выдаче строится иначе, а слаг обязан быть из английских слов.
Согласованность держится на общем пакете, а не на общем тексте, и проверяется
отдельно — числа и даты в обеих версиях обязаны совпасть.

Ничего не публикуется. Готовые файлы — имя и содержимое целиком — ложатся в
базу, и до выпуска их нет нигде: ни в репозитории, ни на сайте. Записывает их
на диск выпуск, и делает это на хосте, а не здесь.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Final

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.features.news.draft_models import NewsClaim, NewsDraft, NewsDraftLocale
from app.features.news.editor import Editor, Written
from app.features.news.emit import EmitError, Emitted, compose, looks_russian
from app.features.news.event_repository import EventRepository
from app.features.news.limits import allowance, announce, budget, spend
from app.features.news.models import NewsEvent, NewsRun
from app.features.news.package import PROMPT_VERSION, Package, Packer
from app.features.news.rewrite import step_back
from app.features.news.session import release
from app.features.news.versions import versions_agree
from app.shared.enums import Locale, NewsDraftState, NewsEventState

log = get_logger(__name__)

#: Сколько событий пишем за прогон. Предел жёсткий: каждое событие — это
#: два вызова дорогой модели, и ошибка в отборе здесь стоит денег, а не
#: времени.
MAX_EVENTS: Final = 5


@dataclass(frozen=True, slots=True)
class NewsroomReport:
    """Чем закончился прогон письма."""

    seen: int
    written: int
    failed: int
    files: int

    def as_dict(self) -> dict[str, object]:
        """Для записи в прогон и для журнала."""
        return {
            "seen": self.seen,
            "written": self.written,
            "failed": self.failed,
            "files": self.files,
        }


class Newsroom:
    """Письмо и выгрузка черновиков."""

    def __init__(
        self,
        session: AsyncSession,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._session = session
        self._repo = EventRepository(session)
        self._client = client
        self._packer = Packer(session, client)

    async def run(self, limit: int = MAX_EVENTS) -> NewsroomReport:
        """Пишет по событиям, которые решено писать."""
        started = datetime.now(UTC)
        spent = await budget(self._session)
        permit = allowance(spent)
        if not permit.may_write:
            await announce(spent, permit)
            return NewsroomReport(0, 0, 0, 0)

        events = await self._ready(limit)
        if not events:
            return NewsroomReport(0, 0, 0, 0)

        written = failed = files = 0
        for event in events:
            made = await self._one(event)
            if made is None:
                failed += 1
                continue
            written += 1
            files += made

        await self._session.commit()
        report = NewsroomReport(seen=len(events), written=written, failed=failed, files=files)
        await self._record(started, report)
        log.info("news_newsroom_done", **report.as_dict())
        return report

    async def _ready(self, limit: int) -> list[NewsEvent]:
        """События, решённые к письму и ещё не написанные."""
        stmt = (
            select(NewsEvent)
            .where(NewsEvent.state == NewsEventState.READY)
            .order_by(NewsEvent.first_seen_at.asc())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).unique().all())

    async def _one(self, event: NewsEvent) -> int | None:
        """Одно событие: пакет, две версии, проверка, файлы."""
        package = await self._packer.build(event)
        if package is None or package.empty:
            log.info("news_no_package", event_id=str(event.id))
            return None

        draft = NewsDraft(
            event_id=event.id,
            version=await self._next_version(event),
            state=NewsDraftState.WRITING,
            model=settings.news_author_model,
            prompt_version=PROMPT_VERSION,
        )
        self._session.add(draft)
        await self._session.flush()

        event.state = NewsEventState.WRITING
        # Письмо — это две модели с доработкой, то есть минуты. Черновик в
        # состоянии «пишется» уходит в базу до вызова, а не после: иначе
        # транзакция ждала бы окончания письма и не дождалась.
        await release(self._session)
        editor = Editor(package, self._client)
        results = {locale: await editor.write(locale) for locale in (Locale.RU, Locale.EN)}
        spend(draft, editor.spent_usd)
        return await self._settle(event, draft, package, results)

    async def _settle(
        self,
        event: NewsEvent,
        draft: NewsDraft,
        package: Package,
        results: dict[Locale, Written],
    ) -> int | None:
        """Разбирает итог письма: записывает, проверяет, выгружает."""
        failure = self._failure(results, package)
        draft.rounds = max(item.rounds for item in results.values())
        draft.quality = {
            locale.value: item.quality.as_dict() if item.quality else None
            for locale, item in results.items()
        }
        self._store_claims(draft, results)

        if failure is not None:
            draft.state = NewsDraftState.FAILED
            draft.failure = failure
            # Событие откладывается, а не отвергается: не написалось сейчас —
            # напишется позже, когда доказательств станет больше. Но не
            # следующим же прогоном (`rewrite.py`).
            await step_back(self._session, event)
            log.info("news_draft_failed", event_id=str(event.id), failure=failure)
            return None

        draft.state = NewsDraftState.READY
        written = self._emit(event, draft, package, results)
        if draft.state is NewsDraftState.FAILED:
            await step_back(self._session, event)
        return written

    @staticmethod
    def _failure(results: dict[Locale, Written], package: Package) -> str | None:
        """Причина, по которой черновик не годится."""
        for locale, item in results.items():
            if not item.ok:
                return f"{locale.value}:{item.failure or 'no_article'}"
            if item.quality is not None and item.quality.verdict != "pass":
                return f"{locale.value}:{item.quality.fatal or 'claims_unconfirmed'}"

        russian, english = results[Locale.RU], results[Locale.EN]
        if english.article is not None and looks_russian(english.article.body_md):
            return "en:written_in_russian"
        if (
            russian.article is not None
            and english.article is not None
            and not versions_agree(
                russian.article.body_md,
                english.article.body_md,
                [source.text for source in package.sources],
            )
        ):
            return "versions_disagree"
        return None

    def _store_claims(self, draft: NewsDraft, results: dict[Locale, Written]) -> None:
        """Складывает утверждения вместе с их судьбой.

        Пишутся все, включая подтверждённые: вопрос «на чём держится эта
        фраза» задают и к вышедшей статье, а не только к забракованной.
        """
        for locale, item in results.items():
            for checked in item.checked:
                self._session.add(
                    NewsClaim(
                        draft_id=draft.id,
                        locale=locale,
                        kind=checked.kind,
                        text=checked.text[:2000],
                        normalized=dict(checked.normalized),
                        status=checked.status,
                        note=checked.note,
                    ),
                )

    def _emit(
        self,
        event: NewsEvent,
        draft: NewsDraft,
        package: Package,
        results: dict[Locale, Written],
    ) -> int | None:
        """Собирает обе версии в файлы и складывает их в базу."""
        russian, english = results[Locale.RU], results[Locale.EN]
        if russian.article is None or russian.meta is None:
            return None
        if english.article is None or english.meta is None:
            return None

        # Дата правки не может быть из будущего: публикация такой файл
        # отклоняет, и она права — «изменено завтра» ложь для поисковика.
        # У события с эмбарго дата как раз в будущем, поэтому берём меньшее.
        updated = min((event.event_at or datetime.now(UTC)).date(), today())
        try:
            first = compose(
                russian.article,
                russian.meta,
                Locale.RU,
                updated=updated,
                sources=_cited(package, russian.article.used_evidence),
            )
            second = compose(
                english.article,
                english.meta,
                Locale.EN,
                updated=updated,
                sources=_cited(package, english.article.used_evidence),
                russian_slug=first.slug,
            )
        except EmitError as exc:
            draft.state = NewsDraftState.FAILED
            draft.failure = f"emit:{exc}"[:120]
            event.state = NewsEventState.TRACKING
            log.warning("news_emit_failed", event_id=str(event.id), error=str(exc))
            return None

        self._record_locale(draft, russian, first, package)
        self._record_locale(draft, english, second, package)
        log.info("news_draft_ready", event_id=str(event.id), ru=first.slug, en=second.slug)
        return 2

    def _record_locale(
        self,
        draft: NewsDraft,
        written: Written,
        file: Emitted,
        package: Package,
    ) -> None:
        """Сохраняет языковую версию черновика."""
        del package
        if written.article is None:
            return
        quality = written.quality
        self._session.add(
            NewsDraftLocale(
                draft_id=draft.id,
                locale=written.locale,
                title=written.article.title[:300],
                slug=file.slug,
                lead=written.article.lead,
                body_md=written.article.body_md,
                seo=written.meta.model_dump() if written.meta else None,
                similarity_to_source=quality.similarity if quality else 0.0,
                readability=quality.readability if quality else 0.0,
                file_name=file.name,
                file_text=file.text,
            ),
        )

    async def _next_version(self, event: NewsEvent) -> int:
        """Номер следующей попытки написать об этом событии."""
        stmt = select(NewsDraft.version).where(NewsDraft.event_id == event.id)
        taken = list((await self._session.scalars(stmt)).all())
        return max(taken, default=0) + 1

    async def _record(self, started: datetime, report: NewsroomReport) -> None:
        """Оставляет след прогона."""
        self._session.add(
            NewsRun(
                stage="newsroom",
                started_at=started,
                finished_at=datetime.now(UTC),
                ok=report.failed < report.seen or report.seen == 0,
                stats=report.as_dict(),
            ),
        )
        await self._session.commit()


def today() -> date:
    """Сегодняшняя дата в UTC — для поля `updated`."""
    return datetime.now(UTC).date()


def _cited(package: Package, numbers: list[int]) -> list[tuple[str, str]]:
    """Источники, на которые опирается версия: названные автором, иначе весь пакет.

    Пустой список ссылок у автора — не повод выпустить новость без
    источников: факты в любом случае взяты из пакета, и пакет целиком честнее,
    чем ни одной ссылки.
    """
    chosen = [s for s in package.sources if s.number in set(numbers)] or package.sources
    return [(s.title or s.org, s.url) for s in chosen]
