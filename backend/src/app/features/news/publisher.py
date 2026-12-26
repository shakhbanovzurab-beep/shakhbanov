"""Шаг 17 конвейера: выпуск материала.

Машина публикует тем же путём, что и человек: кладёт файл в `content/posts/`,
записывает его в историю git и зовёт ту же публикацию, что и `publish.sh`.
Другого пути нет и заводить его нельзя — файл источник истины, и материал,
появившийся мимо файла, следующая публикация перезапишет.

**Выпуск идёт на хосте, а не в воркере,** и это следствие того же правила.
Путь человека — `deploy/scripts/publish.sh`: одноразовый контейнер с
примонтированным каталогом материалов. У воркера ничего этого нет и быть не
должно: его образ собран из одного `backend/`, `/app` намеренно неизменяем,
процесс работает от непривилегированного пользователя, а истории репозитория
он не владелец. Поэтому выпуск зовётся отдельной командой
(`deploy/scripts/news.sh publish`), которая монтирует репозиторий в
одноразовый контейнер, — тем же способом и с теми же правами, что и выпуск
статьи человеком.

Выигрыш от этого прямой, и он не в красоте. Проверка заголовка уже написана.
Правки видны в diff. Неудачную публикацию откатывают как обычный коммит. А
главное — человек и машина правят одно и то же, и не бывает случая, когда
поправленное руками исчезает после ночного прогона.

**Одно событие — одна статья.** Развитие истории правит ту же статью и двигает
`updated`, а не заводит вторую: две конкурирующие страницы об одном событии
хуже и читателю, и в выдаче. Держится это уникальностью по событию в
`news_publications`, а не осторожностью вызывающего.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.features.news.draft_models import NewsDraft, NewsDraftLocale, NewsPublication
from app.features.news.limits import allowance, announce, budget
from app.features.news.models import NewsEvent, NewsRun
from app.features.news.publish_git import (
    GateError,
    PublishError,
    gate,
    git,
    restore,
    snapshot,
    unchanged,
)
from app.features.news.session import release
from app.features.posts.md_files import Material, load
from app.features.posts.md_publish import publish
from app.shared.enums import Locale, NewsDraftState, NewsEventState

log = get_logger(__name__)

#: Куда попадают выпущенные материалы. Каталог задан правилами проекта.
POSTS: Final = Path("content/posts")

#: Права на записанный файл. Умолчание контейнера — 0644 при umask 022, и это
#: то же, что у материалов, написанных человеком.
FILE_MODE: Final = 0o644

#: Сколько материалов выпускаем за прогон. Предел редакционный, а не
#: технический: десять новостей в сутки — это два-три за прогон, и всё, что
#: сверх, означает ошибку в отборе, а не удачный день.
MAX_POSTS: Final = 3

@dataclass(frozen=True, slots=True)
class PublishReport:
    """Чем закончился прогон выпуска."""

    seen: int
    published: int
    updated: int
    failed: int

    def as_dict(self) -> dict[str, object]:
        """Для записи в прогон и для журнала."""
        return {
            "seen": self.seen,
            "published": self.published,
            "updated": self.updated,
            "failed": self.failed,
        }


class Publisher:
    """Выпуск написанного."""

    def __init__(self, session: AsyncSession, root: Path | None = None) -> None:
        self._session = session
        # Корень репозитория: от него считаются пути материалов и в нём
        # выполняется git. Внутри контейнера выпуска репозиторий примонтирован
        # по пути из настройки; параметр — для тестов и для нестандартного
        # монтирования.
        self._root = root or Path(settings.news_repo_root)
        self._posts = self._root / POSTS

    async def run(self, limit: int = MAX_POSTS) -> PublishReport:
        """Выпускает готовые черновики."""
        started = datetime.now(UTC)
        spent = await budget(self._session)
        permit = allowance(spent)
        if not permit.may_publish:
            # Норма выбрана или расход выше предела. Написанное не пропадает:
            # оно останется готовым и выйдет завтра.
            await announce(spent, permit)
            return PublishReport(0, 0, 0, 0)

        left = max(0, settings.news_daily_posts - spent.published)
        drafts = await self._ready(min(limit, left))
        if not drafts:
            return PublishReport(0, 0, 0, 0)

        published = updated = failed = 0
        for draft in drafts:
            try:
                fresh = await self._one(draft)
            except GateError as exc:
                failed += 1
                draft.state = NewsDraftState.FAILED
                draft.failure = f"gate:{exc}"[:120]
                log.warning("news_publish_gate", draft=str(draft.id), problems=str(exc)[:500])
                continue
            except (PublishError, ValueError) as exc:
                failed += 1
                draft.failure = f"publish:{exc}"[:120]
                log.warning("news_publish_failed", draft=str(draft.id), error=str(exc)[:200])
                continue
            published += fresh
            updated += not fresh
            # Публикация одного материала — это сброс кэша фронтенда,
            # переиндексация и уведомление IndexNow. Следующий материал
            # начинает со своей транзакции.
            await release(self._session)

        await self._session.commit()
        report = PublishReport(
            seen=len(drafts),
            published=published,
            updated=updated,
            failed=failed,
        )
        await self._record(started, report)
        log.info("news_publish_done", **report.as_dict())
        return report

    async def _ready(self, limit: int) -> list[NewsDraft]:
        """Черновики, готовые к выпуску и ещё не выпущенные, старые вперёд.

        Выпущенный черновик остаётся `READY`, и прежде он уходил в выпуск
        снова каждые пять минут: 13 октября так поверх исправленного
        человеком файла лёг первоначальный машинный текст. Развитие истории —
        новый черновик того же события, и он выпускается как правка.
        """
        released = select(NewsPublication.id).where(NewsPublication.draft_id == NewsDraft.id)
        stmt = (
            select(NewsDraft)
            .where(NewsDraft.state == NewsDraftState.READY, ~released.exists())
            .order_by(NewsDraft.created_at.asc())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).unique().all())

    async def _one(self, draft: NewsDraft) -> bool:
        """Выпускает один черновик; отвечает, новая ли это публикация."""
        event = await self._session.get(NewsEvent, draft.event_id)
        if event is None:
            raise PublishError("событие исчезло")

        locales = await self._locales(draft)
        russian = locales.get(Locale.RU)
        if russian is None:
            raise PublishError("нет русской версии")

        targets = [self._posts / Path(item.file_name or "").name for item in locales.values()]
        before = snapshot(targets)
        try:
            moved = {locale: self._materialize(item) for locale, item in locales.items()}
            material = self._material(moved[Locale.RU])
            gate(material)
            post = await publish(self._session, material)
        except Exception:
            # Отказ до коммита не оставляет следов в дереве: файл, которого
            # не было, удаляется, прежний возвращается. Брошенный в
            # `content/posts/` незакоммиченный файл остановил бы любую выкатку
            # — и 13 октября так и лежал после отказа публикации.
            restore(before)
            raise

        existing = await self._existing(event)
        sha = await self._commit(moved, russian.slug, new=existing is None)
        if existing is None:
            self._session.add(
                NewsPublication(
                    event_id=event.id,
                    draft_id=draft.id,
                    post_id=post.id,
                    ru_path=str(moved[Locale.RU].relative_to(self._root)),
                    en_path=self._english_path(moved),
                    commit_sha=sha,
                    published_at=datetime.now(UTC),
                ),
            )
            event.state = NewsEventState.PUBLISHED
            log.info("news_published", event_id=str(event.id), slug=russian.slug)
            return True

        existing.draft_id = draft.id
        existing.post_id = post.id
        existing.commit_sha = sha
        existing.revisions += 1
        event.state = NewsEventState.PUBLISHED
        log.info("news_updated", event_id=str(event.id), slug=russian.slug)
        return False

    async def _locales(self, draft: NewsDraft) -> dict[Locale, NewsDraftLocale]:
        """Языковые версии черновика по языкам."""
        stmt = select(NewsDraftLocale).where(NewsDraftLocale.draft_id == draft.id)
        rows = (await self._session.scalars(stmt)).unique().all()
        return {row.locale: row for row in rows}

    async def _existing(self, event: NewsEvent) -> NewsPublication | None:
        """Уже выпущенный материал этого события, если он есть."""
        stmt = select(NewsPublication).where(NewsPublication.event_id == event.id)
        return (await self._session.scalars(stmt)).first()

    def _materialize(self, locale: NewsDraftLocale) -> Path:
        """Записывает файл языковой версии в каталог материалов.

        Содержимое берётся из базы дословно и не пересобирается: гейты и
        сверку фактов прошёл конкретный текст, и выпускать обязаны его. Имя
        тоже из базы — правило «обе версии делят основу имени» применено там,
        где файл собирали, и повторять его здесь значило бы завести вторую
        реализацию одного правила.
        """
        if not locale.file_name or not locale.file_text:
            raise PublishError(f"у версии {locale.locale.value} нет файла")
        name = Path(locale.file_name).name
        if name != locale.file_name:
            # Имя приходит из базы, а не от человека, но путь в имени файла —
            # это запись мимо каталога материалов, и проверять её дешевле, чем
            # объяснять потом.
            raise PublishError(f"имя файла с путём: {locale.file_name}")

        target = self._posts / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(locale.file_text, encoding="utf-8")
        target.chmod(FILE_MODE)
        locale.file_path = str(target.relative_to(self._root))
        return target

    def _material(self, russian: Path) -> Material:
        """Собирает материал из перенесённых файлов.

        Читается тем же кодом, что и материал, написанный руками: разойтись
        им нельзя, иначе машина опубликует то, что человек не смог бы.
        """
        base = russian.with_suffix("")
        english = base.with_name(f"{base.name}.en.md")
        articles = [load(russian)]
        if english.exists():
            articles.append(load(english))
        return Material(identifier=articles[0].slug, articles=tuple(articles))

    def _english_path(self, moved: dict[Locale, Path]) -> str | None:
        """Путь английской версии, если она есть."""
        path = moved.get(Locale.EN)
        return str(path.relative_to(self._root)) if path else None

    async def _commit(self, moved: dict[Locale, Path], slug: str, *, new: bool) -> str:
        """Записывает материал в историю.

        Коммит делается **до** уведомления поисковиков и после записи файлов:
        материал, о котором сказали миру, обязан существовать в истории. Ветка
        одна и линейная — так требуют правила проекта.
        """
        paths = [str(path.relative_to(self._root)) for path in moved.values()]
        await git("add", "--", *paths, cwd=self._root)
        if await unchanged(paths, cwd=self._root):
            # Повторный выпуск без правок: материал уже в истории, и пустой
            # коммит ничего не добавит. Git на такое отвечает отказом, и
            # принять отказ за сбой значило бы считать неудачей отсутствие
            # работы.
            log.info("news_commit_skipped", slug=slug)
            return await git("rev-parse", "HEAD", cwd=self._root)

        action = "публикует" if new else "обновляет"
        await git(
            "commit",
            "-q",
            "-m",
            f"news: машина {action} «{slug}»",
            "--",
            *paths,
            cwd=self._root,
        )
        return await git("rev-parse", "HEAD", cwd=self._root)

    async def _record(self, started: datetime, report: PublishReport) -> None:
        """Оставляет след прогона."""
        self._session.add(
            NewsRun(
                stage="publish",
                started_at=started,
                finished_at=datetime.now(UTC),
                ok=report.failed == 0,
                stats=report.as_dict(),
            ),
        )
        await self._session.commit()
