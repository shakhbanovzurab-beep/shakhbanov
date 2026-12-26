/** Типы ответов API. Соответствуют схемам Pydantic на бэкенде. */

export type Locale = "ru" | "en";
export type PostStatus = "draft" | "scheduled" | "published" | "archived";

export type CategoryBrief = {
  id: string;
  slug: string;
  name: string;
  accent_color: string | null;
};

export type SeriesBrief = {
  id: string;
  slug: string;
  title: string;
  position: number | null;
  total: number | null;
};

export type TagBrief = { id: string; slug: string; name: string };

export type PostStats = {
  views: number;
  unique_readers: number;
  favorites: number;
  comments: number;
  reactions: number;
  completion_rate: number;
  avg_scroll_depth: number;
  /** Фактическое среднее время на странице — в отличие от оценки по объёму текста. */
  avg_dwell_seconds: number;
};

export type PostCard = {
  id: string;
  slug: string;
  title: string;
  lead: string;
  locale: Locale;
  category: CategoryBrief | null;
  series: SeriesBrief | null;
  cover_url: string | null;
  published_at: string | null;
  reading_time_minutes: number;
  difficulty: number;
  is_new: boolean;
  stats: PostStats;
};

export type TocItem = { level: number; title: string; anchor: string };

export type AuthorBrief = {
  id: string;
  display_name: string;
  slug: string;
  avatar_url: string | null;
  bio: string | null;
};

/**
 * Озвучка языковой версии материала.
 *
 * Приезжает вместе со статьёй, но ничего не грузит: здесь только адреса.
 * Звук и ленту меток проигрыватель скачивает по нажатию «Слушать» — читатель,
 * который слушать не собирается, не платит за это ни байтом.
 */
export type PostAudio = {
  url: string;
  /** Лента меток времени по предложениям — отдельный небольшой файл. */
  cues_url: string;
  duration_seconds: number;
  voice: string;
  segment_count: number;
  size_bytes: number;
};

export type PostDetail = PostCard & {
  body_html: string;
  toc: TocItem[];
  author: AuthorBrief;
  tags: TagBrief[];
  word_count: number;
  code_block_count: number;
  math_block_count: number;
  canonical_url: string | null;
  is_indexable: boolean;
  seo_title: string;
  seo_description: string;
  og_title: string | null;
  og_description: string | null;
  og_image_url: string | null;
  available_locales: Locale[];
  /**
   * Адрес материала на каждом языке, где он существует.
   *
   * Слаг принадлежит языковой версии: у английской он собран из английских
   * слов, а не транслитерирован с русского. Без этой карты hreflang объявил
   * бы английской версии русский адрес.
   */
  locale_slugs: Partial<Record<Locale, string>>;
  updated_at: string;
  /** Дата содержательной правки; null, пока материал не правили. */
  content_updated_at: string | null;
  /** Озвучка этой языковой версии; null — её нет или текст под ней устарел. */
  audio: PostAudio | null;
  /** Опровержение этой языковой версии (N-02); null — его нет. */
  correction: PostCorrection | null;
};

/**
 * Опровержение: когда, что было неверно и что верно.
 *
 * Статья с ошибкой не удаляется — она показывает этот блок над текстом и
 * объявляет его в разметке как `correction` (N-02).
 */
export type PostCorrection = {
  /** Дата опровержения, `ГГГГ-ММ-ДД`. */
  on: string;
  wrong: string;
  right: string;
};

export type Page<T> = { items: T[]; total: number; limit: number; offset: number };

/**
 * Лента с курсором.
 *
 * Смещение на растущей сверху ленте пропускает и повторяет строки при каждой
 * вставке: пока читатель листает уведомления, приходит новое — и вторая
 * страница показывает конец первой. Курсор непрозрачен для клиента: его
 * единственное назначение — вернуться в следующий запрос как есть.
 */
export type CursorPage<T> = { items: T[]; next_cursor: string | null };

export type ContinueReadingItem = {
  post: PostCard;
  percent: number;
  minutes_left: number;
  /** Раздел, на котором читатель остановился; null — материал открывается сверху. */
  anchor: string | null;
};

export type RecSurface =
  | "home_carousel"
  | "article_footer"
  | "sidebar"
  | "search_idle"
  | "empty_results";

export type RecommendationItem = {
  post: PostCard;
  score: number;
  position: number;
  /** Код причины показа; текстом его делает интерфейс, если покажет. */
  reason: "similar_to_read" | "your_section" | "fresh" | "popular" | "similar" | null;
};

export type RecommendationResponse = {
  request_id: string;
  surface: RecSurface;
  strategy: string;
  model_version: string;
  items: RecommendationItem[];
};

export type CategoryRead = {
  id: string;
  slug: string;
  name: string;
  description: string | null;
  accent_color: string | null;
  post_count: number;
};

export type SeriesRead = {
  id: string;
  slug: string;
  title: string;
  description: string | null;
  post_count: number;
  position: number;
};

export type TagRead = { id: string; slug: string; name: string; post_count: number };

/** Проект на витрине `/projects`: описание уже на языке читателя. */
export type ProjectRead = {
  id: string;
  slug: string;
  name: string;
  href: string;
  /** Видимая подпись адреса: домен читается лучше, чем полный URL. */
  domain: string;
  logo_url: string;
  since_year: number;
  summary: string;
  stack: string[];
};

export type SearchHit = { post: PostCard; snippet: string; score: number };
export type SearchResponse = { query: string; total: number; hits: SearchHit[] };

export type PaletteAction = { key: string; label: string; hint: string | null };
export type PaletteResponse = {
  posts: PostCard[];
  categories: { slug: string; name: string }[];
  actions: PaletteAction[];
};

export type Citation = { slug: string; title: string; meta: string | null };

export type LeoMessage = {
  id: string;
  role: string;
  content: string;
  blocks: Record<string, unknown>[];
  citations: Citation[];
  created_at: string;
};

export type TraceStep = {
  label: string;
  tool: string | null;
  duration_ms: number;
  is_error: boolean;
};
