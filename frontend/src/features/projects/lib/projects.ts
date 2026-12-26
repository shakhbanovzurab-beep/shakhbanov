import type { Locale } from "@/shared/api/types";

/**
 * Тексты витрины проектов: заголовок, лид и подписи карточек.
 *
 * Сами проекты сюда не входят — они живут в базе и правятся из админки.
 * Здесь остались только слова самой страницы: их пишет не автор проектов, а
 * тот, кто переводит интерфейс, и меняются они вместе с языком, а не вместе
 * с содержимым витрины.
 */

export type ProjectsContent = {
  title: string;
  /** Первый абзац: он же описание страницы в метаданных и в разметке. */
  lead: string;
  /** Доступное имя списка карточек. */
  listLabel: string;
  /** Подпись строки со стеком внутри карточки. */
  stackLabel: string;
  /** Текст ссылки на сайт проекта. */
  visit: string;
  /** Что показать вместо ряда карточек, пока проектов нет. */
  empty: string;
};

const ru: ProjectsContent = {
  title: "Проекты",
  lead:
    "Здесь то, что я довёл до работающего продукта, а не оставил в ноутбуке: " +
    "сервисы, которыми пользуются вне моего компьютера.",
  listLabel: "Список проектов",
  stackLabel: "Стек",
  visit: "Открыть сайт",
  empty: "Проекты появятся здесь, как только первый из них выйдет наружу.",
};

const en: ProjectsContent = {
  title: "Projects",
  lead:
    "What I took all the way to a working product rather than leaving in a notebook: " +
    "services people use outside my own machine.",
  listLabel: "Project list",
  stackLabel: "Stack",
  visit: "Open the site",
  empty: "Projects will show up here as soon as the first one ships.",
};

const CONTENT: Record<Locale, ProjectsContent> = { ru, en };

/** Текст страницы на языке читателя. */
export function getProjectsContent(locale: Locale): ProjectsContent {
  return CONTENT[locale];
}
