import { Manrope, Unbounded } from "next/font/google";

/**
 * Шрифты сайта.
 *
 * Подключены через next/font: файлы приезжают с нашего домена, без
 * обращения к fonts.gstatic.com и без скачка вёрстки при загрузке.
 * Модуль общий для обоих корневых макетов — публичного и админского.
 */
export const unbounded = Unbounded({
  subsets: ["latin", "cyrillic"],
  weight: ["500", "700"],
  variable: "--font-unbounded",
  display: "swap",
});

/**
 * Телесный шрифт.
 *
 * Прототип ставил сюда Figtree, у которого нет кириллицы. Латиница шла
 * Figtree, а всё русское — системным шрифтом читателя, то есть внутри одного
 * абзаца соседние слова набирались разными гарнитурами: «Data scientist» одной,
 * «аналитик данных» другой. На сайте, где текст русский, это не мелочь вкуса,
 * а разнобой в каждой строке.
 *
 * Manrope закрывает обе письменности одной гарнитурой и по рисунку —
 * геометрический гротеск с открытыми формами — остаётся тем же, чем в макете
 * был Figtree.
 */
export const manrope = Manrope({
  subsets: ["latin", "cyrillic"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-manrope",
  display: "swap",
});

/** Классы с переменными шрифтов — ставятся на <html>. */
export const fontVariables = `${unbounded.variable} ${manrope.variable}`;
