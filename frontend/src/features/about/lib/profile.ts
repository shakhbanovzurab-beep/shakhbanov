import type { Locale } from "@/shared/api/types";

/**
 * Страница «Обо мне»: текст владельца и его подтверждённые профили.
 *
 * Текст живёт здесь, а не в словаре интерфейса: это не подписи кнопок, а
 * высказывание конкретного человека о себе. Словарь переводится целиком при
 * добавлении языка, а такой текст переписывает только автор.
 *
 * Страница автора (`/author/zurab`) остаётся оглавлением написанного: она
 * собирается из API и перечисляет материалы. Здесь — рассказ о человеке,
 * поэтому и разметка разная: `AboutPage` против `ProfilePage`.
 */

/** Имя в том виде, в каком оно уже стоит на главной и в разметке автора. */
export const PROFILE_NAME = "Зураб Шахбанов";

/**
 * То же имя латиницей.
 *
 * Не перевод, а второе написание одного имени: английская страница ставит
 * его в заголовок, разметка — в `alternateName`, чтобы поисковик знал, что
 * «Зураб Шахбанов» и «Zurab Shakhbanov» — один человек, а не два.
 */
export const PROFILE_NAME_LATIN = "Zurab Shakhbanov";

/** Написание имени для страницы на этом языке: английской — латиницей. */
export function profileName(locale: Locale): string {
  return locale === "en" ? PROFILE_NAME_LATIN : PROFILE_NAME;
}

/** Слаг автора: связывает страницу с уже существующим узлом Person. */
export const PROFILE_SLUG = "zurab";

/**
 * Портрет владельца.
 *
 * В `public` лежит только сжатый webp 1080×1080 (исходник 1254×1254, 2 МБ):
 * всё содержимое `public` едет
 * в образ и раздаётся наружу. Заменили исходник — пересоберите webp, иначе
 * сайт продолжит показывать прежний снимок. Размеры объявлены здесь, чтобы вёрстка
 * знала соотношение сторон до загрузки файла и не дёргала макет.
 */
export const PROFILE_PHOTO = { src: "/about/zurab.webp", width: 1080, height: 1080 } as const;

export type SocialKey = "linkedin" | "github" | "telegram";

export type SocialLink = {
  key: SocialKey;
  /** Название сервиса — оно же видимая подпись ссылки. */
  label: string;
  href: string;
  /** Имя профиля: читателю оно говорит больше, чем голый адрес. */
  handle: string;
};

/**
 * Профили, подтверждённые владельцем.
 *
 * Тот же список уходит в `sameAs` разметки: непроверенных адресов здесь быть
 * не может — ссылка на чужой профиль это утверждение о личности, а не
 * недостающая оптимизация.
 */
export const SOCIAL_LINKS: readonly SocialLink[] = [
  {
    key: "linkedin",
    label: "LinkedIn",
    href: "https://www.linkedin.com/in/shakhbanov/",
    handle: "in/shakhbanov",
  },
  {
    key: "github",
    label: "GitHub",
    href: "https://github.com/shakhbanov",
    handle: "shakhbanov",
  },
  {
    key: "telegram",
    label: "Telegram",
    href: "https://t.me/stechkin",
    handle: "@stechkin",
  },
];

export type AboutContent = {
  /** Имя в написании этого языка: на английской странице оно латиницей. */
  name: string;
  title: string;
  /** Первый абзац: он же описание страницы в метаданных и в разметке. */
  lead: string;
  paragraphs: readonly string[];
  socialsHeading: string;
  /** Подпись ряда ссылок вглубь сайта — она же его доступное имя. */
  linksLabel: string;
  allPosts: string;
};

const ru: AboutContent = {
  name: PROFILE_NAME,
  title: "Обо мне",
  lead:
    "Меня зовут Зураб и я создал этот блог, чтобы делиться своими знаниями, опытом и " +
    "исследованиями в области анализа данных и машинного обучения.",
  paragraphs: [
    "Я буду рад, если мои материалы станут полезными для начинающих специалистов, которые " +
      "также интересуются этой областью. Вместе мы можем создать интересные проекты и получить " +
      "новый опыт работы с данными и достигать новых высот в наших профессиональных достижениях.",
  ],
  socialsHeading: "Где меня найти:",
  linksLabel: "Что дальше",
  allPosts: "Читать блог",
};

const en: AboutContent = {
  name: PROFILE_NAME_LATIN,
  title: "About me",
  lead:
    "My name is Zurab, and I built this blog to share my knowledge, my experience and my " +
    "research in data analysis and machine learning.",
  paragraphs: [
    "I would be glad if what I write turns out useful to people who are only starting out in " +
      "this field. Together we can build interesting projects, gain new experience working with " +
      "data and reach new heights in what we do professionally.",
  ],
  socialsHeading: "Where to find me:",
  linksLabel: "Where to go next",
  allPosts: "Read the blog",
};

const CONTENT: Record<Locale, AboutContent> = { ru, en };

/** Текст страницы на языке читателя. */
export function getAboutContent(locale: Locale): AboutContent {
  return CONTENT[locale];
}
