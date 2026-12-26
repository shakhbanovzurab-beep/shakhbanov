"""Новостная машина: черновик, его языковые версии и утверждения, выпущенная статья."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Float, ForeignKey, Index, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.shared.enums import Locale, NewsClaimKind, NewsClaimStatus, NewsDraftState

if TYPE_CHECKING:
    from app.features.news.models import NewsEvent


class NewsDraft(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Попытка написать статью о событии.

    Версия, а не перезапись: доработка порождает новую версию, и прежняя
    остаётся. Иначе невозможно ответить, что именно проверяющий забраковал в
    прошлый раз, а без этого доработка превращается в лотерею.

    `prompt_version` обязателен. Промты меняются, и статьи месячной давности
    написаны по другим правилам; без отметки версии их качество нельзя ни
    объяснить, ни сравнить.
    """

    __tablename__ = "news_drafts"
    __table_args__ = (UniqueConstraint("event_id", "version"),)

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_events.id", ondelete="CASCADE"),
        index=True,
    )
    version: Mapped[int] = mapped_column(SmallInteger, default=1)
    state: Mapped[NewsDraftState] = mapped_column(
        default=NewsDraftState.WRITING,
        index=True,
    )
    model: Mapped[str] = mapped_column(String(128))
    prompt_version: Mapped[str] = mapped_column(String(32))
    #: Сколько кругов доработки прошло. Потолок — в коде; здесь то, что было.
    rounds: Mapped[int] = mapped_column(SmallInteger, default=0)
    #: Разбор качества целиком: доля подтверждённых утверждений, совпадение с
    #: источником, читаемость. По нему отказ читается, а не пересчитывается.
    quality: Mapped[dict[str, object] | None] = mapped_column(JSONB, default=None)
    failure: Mapped[str | None] = mapped_column(String(120), default=None)
    #: Во что обошлась попытка. Считается по ответу провайдера, а не по
    #: прикидке: цена письма — главная статья расхода машины.
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)

    event: Mapped["NewsEvent"] = relationship(back_populates="drafts")
    locales: Mapped[list["NewsDraftLocale"]] = relationship(
        back_populates="draft",
        cascade="all, delete-orphan",
    )
    claims: Mapped[list["NewsClaim"]] = relationship(
        back_populates="draft",
        cascade="all, delete-orphan",
    )


class NewsDraftLocale(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Языковая версия черновика.

    Английская версия пишется из того же пакета отдельным вызовом, а не
    переводится с русской: перевод новостного текста звучит переводом,
    заголовок в англоязычной выдаче строится иначе, а слаг обязан быть из
    английских слов, а не транслитерацией.
    """

    __tablename__ = "news_draft_locales"
    __table_args__ = (UniqueConstraint("draft_id", "locale"),)

    draft_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_drafts.id", ondelete="CASCADE"),
        index=True,
    )
    locale: Mapped[Locale] = mapped_column()

    title: Mapped[str] = mapped_column(String(300))
    slug: Mapped[str] = mapped_column(String(200))
    lead: Mapped[str] = mapped_column(Text)
    body_md: Mapped[str] = mapped_column(Text)
    #: Пакет метаданных: заголовок и описание для выдачи, ключевые слова,
    #: превью для соцсетей. Длины проверяются кодом после ответа модели.
    seo: Mapped[dict[str, object] | None] = mapped_column(JSONB, default=None)

    #: Доля текста, совпадающая с источником. Не метафора, а число: пересказ
    #: подряд запрещён, и запрет должен быть проверяемым.
    similarity_to_source: Mapped[float] = mapped_column(Float, default=0.0)
    readability: Mapped[float] = mapped_column(Float, default=0.0)
    #: Имя файла, под которым версия выйдет: `имя.md` и `имя.en.md` делят
    #: основу, потому что материал собирается из соседних файлов.
    file_name: Mapped[str | None] = mapped_column(String(200), default=None)
    #: Содержимое файла целиком — заголовок и тело, как оно ляжет на диск.
    #: Хранится дословно, а не пересобирается при выпуске: гейты и сверку
    #: фактов прошёл конкретный текст, и выпускать обязаны его.
    file_text: Mapped[str | None] = mapped_column(Text, default=None)
    #: Путь выпущенного файла в репозитории. Появляется на выпуске, до него
    #: пуст: файла ещё нет нигде, кроме базы.
    file_path: Mapped[str | None] = mapped_column(String(500), default=None)

    draft: Mapped[NewsDraft] = relationship(back_populates="locales")


class NewsClaim(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Атомарное утверждение текста и его судьба при сверке.

    Единица проверки — не абзац и не предложение, а утверждение: «контекст 2
    млн токенов» проверяемо, а предложение, где это сказано между делом, —
    нет. Сверка идёт кодом против сохранённого текста источника; модель здесь
    только раскладывает текст на атомы.
    """

    __tablename__ = "news_claims"
    __table_args__ = (Index("ix_news_claims_draft_status", "draft_id", "status"),)

    draft_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_drafts.id", ondelete="CASCADE"),
        index=True,
    )
    locale: Mapped[Locale] = mapped_column()
    kind: Mapped[NewsClaimKind] = mapped_column(index=True)
    text: Mapped[str] = mapped_column(Text)
    #: Разобранный вид утверждения: значение с единицей, дата, говорящий.
    #: Сверять кодом можно только его, а не человеческую формулировку.
    normalized: Mapped[dict[str, object] | None] = mapped_column(JSONB, default=None)

    evidence_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("news_evidence.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )
    status: Mapped[NewsClaimStatus] = mapped_column(
        default=NewsClaimStatus.UNSUPPORTED,
        index=True,
    )
    note: Mapped[str | None] = mapped_column(String(300), default=None)

    draft: Mapped[NewsDraft] = relationship(back_populates="claims")


class NewsPublication(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Выпущенный материал и его связь с событием.

    Строка на событие, а не на выпуск: одно событие — одна статья. Развитие
    истории правит ту же статью и двигает `updated_at`, а не заводит вторую.
    Уникальность по событию — то, что делает повторный прогон безопасным:
    машина, дважды решившая написать об одном и том же, второй раз обновит,
    а не опубликует.

    `retracted_at` существует потому, что издание обязано уметь ошибаться
    вслух. Опровергнутая статья не удаляется: тихое удаление лишает читателя
    возможности узнать, что его ввели в заблуждение.
    """

    __tablename__ = "news_publications"
    __table_args__ = (UniqueConstraint("event_id"),)

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_events.id", ondelete="CASCADE"),
        index=True,
    )
    draft_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("news_drafts.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )
    post_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("posts.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )

    #: Пути файлов в каталоге материалов. Источник истины — они, а не строка
    #: в базе: правка статьи начинается с файла.
    ru_path: Mapped[str] = mapped_column(String(500))
    en_path: Mapped[str | None] = mapped_column(String(500), default=None)
    #: Коммит, которым материал попал в историю.
    commit_sha: Mapped[str | None] = mapped_column(String(64), default=None)

    published_at: Mapped[datetime] = mapped_column()
    revisions: Mapped[int] = mapped_column(SmallInteger, default=0)
    retracted_at: Mapped[datetime | None] = mapped_column(default=None)
    retraction_reason: Mapped[str | None] = mapped_column(Text, default=None)

    event: Mapped["NewsEvent"] = relationship(back_populates="publication")


__all__ = [
    "NewsClaim",
    "NewsDraft",
    "NewsDraftLocale",
    "NewsPublication",
]
