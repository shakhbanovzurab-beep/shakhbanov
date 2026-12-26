import type { MetadataRoute } from "next";

/**
 * Манифест веб-приложения.
 *
 * Нужен ради push на iPhone и iPad: Safari там даёт Push API только сайту,
 * добавленному на экран «Домой» и открытому оттуда как отдельное приложение
 * (`display: standalone`). Без манифеста такое приложение — просто закладка,
 * и кнопка «Включить push» в кабинете не появилась бы никогда.
 *
 * Офлайн-режима и кэша здесь нет: сервис-воркер сайта занят только
 * уведомлениями (`public/sw.js`).
 */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Шахбанов",
    short_name: "Шахбанов",
    description: "Инфраструктура данных, математика для ML и продуктовая аналитика",
    lang: "ru",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#faf9f7",
    theme_color: "#faf9f7",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
  };
}
