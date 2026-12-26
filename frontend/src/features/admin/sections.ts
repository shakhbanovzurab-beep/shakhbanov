/**
 * Разделы админки.
 *
 * Порядок, подписи, подзаголовки и иконки — из прототипа админки;
 * менять их нельзя. Иконки Lucide инлайном,
 * stroke-width 1.7 на сетке 24px.
 *
 * Исключение — «Проекты»: витрины проектов в прототипе нет вовсе, раздел
 * заведён позже по прямой просьбе владельца. Иконка нарисована в той же
 * манере, что и остальные; при следующем обновлении дизайн-пакета раздел
 * нужно свести с макетом, а не наоборот.
 *
 * Так же заведены «Товары» и «Платежи» — продажа материалов из статей и
 * пожертвования через Т-Банк. Стоят сразу за «Проектами»: это тоже витрина и
 * её деньги, а не работа с текстом.
 */
export type AdminSection = {
  key: string;
  slug: string;
  label: string;
  title: string;
  sub: string;
  icon: string;
  /** Раздел следующей очереди: в прототипе он тоже заглушка. */
  stub?: boolean;
};

export const ADMIN_SECTIONS: AdminSection[] = [
  {
    key: "dash",
    slug: "",
    label: "Дашборд",
    title: "Дашборд",
    sub: "за последние 14 дней",
    icon: '<rect x="3" y="3" width="7.5" height="8.5" rx="2"/><rect x="13.5" y="3" width="7.5" height="5" rx="2"/><rect x="3" y="14.5" width="7.5" height="6.5" rx="2"/><rect x="13.5" y="11" width="7.5" height="10" rx="2"/>',
  },
  {
    key: "posts",
    slug: "/posts",
    label: "Статьи",
    title: "Статьи",
    sub: "все материалы и черновики",
    icon: '<rect x="4" y="3" width="16" height="18" rx="2.5"/><path d="M8 8h8M8 12h8M8 16h5"/>',
  },
  {
    key: "editor",
    slug: "/editor",
    label: "Редактор",
    title: "Редактор статьи",
    sub: "markdown, превью и метаданные",
    icon: '<path d="M4 20h4L19 9a2.5 2.5 0 0 0-3.5-3.5L4.5 16.5 4 20z"/><path d="M14.5 6.5l3.5 3.5"/>',
  },
  {
    key: "projects",
    slug: "/projects",
    label: "Проекты",
    title: "Проекты",
    sub: "витрина на сайте",
    icon: '<rect x="3" y="4.5" width="7" height="7" rx="2"/><rect x="14" y="4.5" width="7" height="7" rx="2"/><rect x="3" y="15" width="7" height="4.5" rx="2"/><rect x="14" y="15" width="7" height="4.5" rx="2"/>',
  },
  {
    key: "shop",
    slug: "/shop",
    label: "Товары",
    title: "Товары",
    sub: "цифровые материалы в статьях",
    icon: '<path d="M5 7.5h14l-1.2 11a2 2 0 0 1-2 1.8H8.2a2 2 0 0 1-2-1.8z"/><path d="M9 10V6.5a3 3 0 0 1 6 0V10"/>',
  },
  {
    key: "payments",
    slug: "/payments",
    label: "Платежи",
    title: "Платежи",
    sub: "пожертвования и покупки",
    icon: '<rect x="3" y="5.5" width="18" height="13" rx="2.5"/><path d="M3 10h18M7 15h4"/>',
  },
  {
    key: "moderation",
    slug: "/moderation",
    label: "Модерация",
    title: "Модерация комментариев",
    sub: "очередь премодерации",
    icon: '<path d="M21 11.5a8.5 8.5 0 0 1-11.9 7.8L4 21l1.7-5.1A8.5 8.5 0 1 1 21 11.5z"/><path d="M9 11h6"/>',
  },
  {
    key: "users",
    slug: "/users",
    label: "Пользователи",
    title: "Пользователи",
    sub: "аккаунты и роли",
    icon: '<circle cx="9" cy="8" r="3.5"/><path d="M3 20a6 6 0 0 1 12 0"/><path d="M16.5 5.2a3.5 3.5 0 0 1 0 6.6"/><path d="M18 20a5.6 5.6 0 0 0-2.2-4.4"/>',
    stub: true,
  },
  {
    key: "taxonomy",
    slug: "/taxonomy",
    label: "Категории и теги",
    title: "Категории и теги",
    sub: "рубрики блога",
    icon: '<path d="M4 9.5h16M4 14.5h16M10 4l-1.5 16M16 4l-1.5 16"/>',
    stub: true,
  },
  {
    key: "media",
    slug: "/media",
    label: "Медиа",
    title: "Медиа-библиотека",
    sub: "изображения и файлы",
    icon: '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><circle cx="8.5" cy="10" r="1.6"/><path d="M4 17l4.5-4.5L13 17l3-3 4 4"/>',
    stub: true,
  },
  {
    key: "analytics",
    slug: "/analytics",
    label: "Аналитика чтения",
    title: "Аналитика чтения",
    sub: "глубина, дочитываемость, пути",
    icon: '<path d="M3 16c2.5 0 3-8 5.5-8s3 6 5.5 6 3-7 7-7"/><path d="M3 20h18"/>',
    stub: true,
  },
  {
    key: "recsys",
    slug: "/recsys",
    label: "Recsys",
    title: "Настройки рекомендаций",
    sub: "веса ранжирования и поверхности",
    icon: '<path d="M12 3.5l2.3 5 5.2.6-3.9 3.6 1.1 5.3-4.7-2.7-4.7 2.7 1.1-5.3L4.5 9.1l5.2-.6z"/>',
  },
  {
    key: "leo",
    slug: "/leo",
    label: "Логи Leo",
    title: "Leo",
    sub: "диалоги, стоимость, промпт",
    icon: '<rect x="3.5" y="4.5" width="17" height="15" rx="4.5"/><path d="M9.5 10.5v3M14.5 10.5v3"/>',
  },
  {
    key: "ads",
    slug: "/ads",
    label: "Реклама",
    title: "Рекламные блоки",
    sub: "места и кампании",
    icon: '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><path d="M6.8 15l2.4-6 2.4 6M7.6 13.2h3.2"/><path d="M17.4 9v6h-1.6a2.4 2.4 0 0 1 0-4.8h1.6"/>',
    stub: true,
  },
  {
    key: "seo",
    slug: "/seo",
    label: "SEO и переводы",
    title: "SEO и переводы",
    sub: "ru / en",
    icon: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.5 2.6 2.5 14.4 0 17M12 3.5c-2.5 2.6-2.5 14.4 0 17"/>',
    stub: true,
  },
];
