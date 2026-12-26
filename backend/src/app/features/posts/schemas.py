"""Pydantic-схемы слайса материалов."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.shared.enums import Locale, PostStatus
from app.shared.seo_text import SEO_DESCRIPTION_LIMIT

# Небольшой запас над лимитом выдачи: описание, написанное редакцией под
# конкретный запрос, имеет право быть чуть длиннее сгенерированного.
SEO_DESCRIPTION_MAX = SEO_DESCRIPTION_LIMIT + 40

SortOrder = Literal["new", "popular", "discussed"]


class TocItem(BaseModel):
    """Пункт оглавления материала."""

    level: int
    title: str
    anchor: str


class AuthorBrief(BaseModel):
    """Краткая карточка автора для списков и статьи."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    display_name: str
    slug: str
    avatar_url: str | None = None
    bio: str | None = None


class CategoryBrief(BaseModel):
    """Раздел в карточке материала."""

    id: UUID
    slug: str
    name: str
    accent_color: str | None = None


class SeriesBrief(BaseModel):
    """Серия, к которой относится материал."""

    id: UUID
    slug: str
    title: str
    position: int | None = None
    total: int | None = None


class TagBrief(BaseModel):
    """Тег материала."""

    id: UUID
    slug: str
    name: str


class PostStatsRead(BaseModel):
    """Публичные счётчики материала."""

    model_config = ConfigDict(from_attributes=True)

    views: int = 0
    unique_readers: int = 0
    favorites: int = 0
    comments: int = 0
    reactions: int = 0
    completion_rate: float = 0.0
    avg_scroll_depth: float = 0.0
    # Фактическая продолжительность чтения — в отличие от оценки по объёму текста.
    avg_dwell_seconds: float = 0.0


class PostAudioRead(BaseModel):
    """Озвучка языковой версии в ответе страницы статьи.

    Едет вместе с материалом, а не отдельным запросом: страница статьи уже
    кэшируется целиком, и второе обращение стоило бы лишнего похода к API
    каждому читателю — включая тех, кто слушать не собирается. Сами файлы
    при этом не грузятся: здесь только адреса, а звук и ленту меток
    проигрыватель скачивает по нажатию.
    """

    url: str
    #: Лента меток времени по предложениям — отдельный небольшой файл.
    cues_url: str
    duration_seconds: int
    voice: str
    segment_count: int
    size_bytes: int


class PostCard(BaseModel):
    """Карточка в ленте, списке и рекомендациях."""

    id: UUID
    slug: str
    title: str
    lead: str
    locale: Locale
    category: CategoryBrief | None = None
    series: SeriesBrief | None = None
    cover_url: str | None = None
    published_at: datetime | None = None
    reading_time_minutes: int
    difficulty: int
    is_new: bool = False
    stats: PostStatsRead = Field(default_factory=PostStatsRead)


#: Длина каждой части опровержения. Это две-три фразы, а не вторая статья.
CORRECTION_MAX = 1000


class Correction(BaseModel):
    """Опровержение языковой версии (N-02): когда, что было неверно, что верно.

    Статья с ошибкой не удаляется — она получает блок над текстом и
    `correction` в разметке. Тихое удаление хуже самой ошибки: оно лишает
    читателя возможности узнать, что его ввели в заблуждение.
    """

    on: date
    wrong: Annotated[str, Field(min_length=1, max_length=CORRECTION_MAX)]
    right: Annotated[str, Field(min_length=1, max_length=CORRECTION_MAX)]


class PostDetail(PostCard):
    """Полный материал со всеми полями страницы статьи."""

    body_html: str
    toc: list[TocItem] = Field(default_factory=list)
    author: AuthorBrief
    tags: list[TagBrief] = Field(default_factory=list)
    word_count: int
    code_block_count: int
    math_block_count: int
    canonical_url: str | None = None
    is_indexable: bool = True
    seo_title: str
    seo_description: str
    og_title: str | None = None
    og_description: str | None = None
    og_image_url: str | None = None
    available_locales: list[Locale] = Field(default_factory=list)
    # Адрес материала на каждом языке, где он существует. Без этой карты
    # страница собрала бы hreflang из одного слага, объявив английской версии
    # русский адрес: у языковых версий адреса разные.
    locale_slugs: dict[Locale, str] = Field(default_factory=dict)
    updated_at: datetime
    # Дата содержательной правки. Может отсутствовать у материалов,
    # заведённых до появления поля.
    content_updated_at: datetime | None = None
    #: Озвучка этой языковой версии; None — её нет или текст под ней устарел.
    audio: PostAudioRead | None = None
    #: Опровержение этой языковой версии (N-02); None — его нет.
    correction: Correction | None = None


class PostListFilters(BaseModel):
    """Фильтры списка материалов."""

    category: str | None = None
    # Раздел, который из списка убирается: лента статей идёт без новостей (D-09).
    exclude_category: str | None = None
    tag: str | None = None
    series: str | None = None
    author: str | None = None
    query: Annotated[str | None, Field(max_length=200)] = None
    sort: SortOrder = "new"


class TranslationWrite(BaseModel):
    """Языковая версия материала при создании и правке."""

    locale: Locale
    title: Annotated[str, Field(min_length=1, max_length=300)]
    lead: Annotated[str, Field(min_length=1, max_length=1000)]
    body_md: str
    # Адрес этой языковой версии. Пусто — выводится из её заголовка, и для
    # английской версии это английские слова, а не транслитерация русской.
    slug: Annotated[str | None, Field(max_length=200, pattern=r"^[a-z0-9-]+$")] = None
    seo_title: Annotated[str | None, Field(max_length=300)] = None
    # Потолок описания — не «сколько влезет в столбец», а сколько показывает
    # выдача. Прежние 500 пропускали в базу 295-символьную склейку заголовка
    # с первым предложением: она проходила проверку и уезжала в <meta> как
    # готовая фраза. Всё сверх лимита поисковик обрезает сам и обрезает там,
    # где удобно ему, а не там, где кончается мысль.
    seo_description: Annotated[str | None, Field(max_length=SEO_DESCRIPTION_MAX)] = None
    seo_keywords: Annotated[str | None, Field(max_length=500)] = None
    og_title: Annotated[str | None, Field(max_length=300)] = None
    og_description: Annotated[str | None, Field(max_length=500)] = None
    correction: Correction | None = None


class PostCreate(BaseModel):
    """Создание материала из админки.

    Слаг необязателен: по умолчанию он выводится из заголовка — по-русски
    транслитерацией под Яндекс, по-английски естественным адресом под
    Google. Редактор задаёт его руками только тогда, когда адрес важнее
    заголовка; во всех остальных случаях ручной ввод — источник опечаток.
    """

    slug: Annotated[str | None, Field(max_length=200, pattern=r"^[a-z0-9-]+$")] = None
    status: PostStatus = PostStatus.DRAFT
    category_id: UUID | None = None
    series_id: UUID | None = None
    series_position: int | None = None
    tag_ids: list[UUID] = Field(default_factory=list)
    cover_url: str | None = None
    og_image_url: str | None = None
    canonical_url: str | None = None
    is_indexable: bool = True
    scheduled_at: datetime | None = None
    translations: Annotated[list[TranslationWrite], Field(min_length=1)]


class PostUpdate(BaseModel):
    """Частичное обновление материала."""

    slug: Annotated[str | None, Field(max_length=200, pattern=r"^[a-z0-9-]+$")] = None
    status: PostStatus | None = None
    category_id: UUID | None = None
    series_id: UUID | None = None
    series_position: int | None = None
    tag_ids: list[UUID] | None = None
    cover_url: str | None = None
    og_image_url: str | None = None
    canonical_url: str | None = None
    is_indexable: bool | None = None
    scheduled_at: datetime | None = None
    translations: list[TranslationWrite] | None = None


class SlugResolution(BaseModel):
    """Текущий адрес материала, найденный по его прежнему слагу."""

    slug: str


class ReadingProgressWrite(BaseModel):
    """Отчёт клиента о прогрессе чтения."""

    percent: Annotated[float, Field(ge=0.0, le=1.0)]
    scroll_depth: Annotated[float, Field(ge=0.0, le=1.0)]
    seconds_spent: Annotated[int, Field(ge=0, le=86_400)]
    #: Якорь последнего пройденного заголовка — точка возврата к чтению.
    anchor: Annotated[str | None, Field(max_length=120)] = None
    #: Предложение, на котором читатель остановился: общая точка чтения и
    #: слушания. Приходит и от прокрутки страницы, и от проигрывателя.
    segment: Annotated[int | None, Field(ge=0, le=100_000)] = None


class ContinueReadingItem(BaseModel):
    """Строка блока «Продолжить чтение»."""

    post: PostCard
    percent: float
    minutes_left: int
    #: Раздел, на котором читатель остановился; None — материал открывается сверху.
    anchor: str | None = None
    #: Предложение, на котором читатель остановился.
    segment: int | None = None
