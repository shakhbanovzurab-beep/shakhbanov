import { createRequire } from "node:module";

import type { NextConfig } from "next";
import type { RemotePattern } from "next/dist/shared/lib/image-config";

const require = createRequire(import.meta.url);

/**
 * Откуда приходят загруженные файлы.
 *
 * Значение вшивается на сборке (`NEXT_PUBLIC_MEDIA_BASE_URL`) и читается
 * сервером при старте: `next.config.ts` нужен обоим.
 */
const MEDIA_BASE_URL =
  process.env.NEXT_PUBLIC_MEDIA_BASE_URL ?? "https://cdn.shakhbanov.org";

/** Правило `remotePatterns` для настроенного хранилища. */
function mediaPattern(): RemotePattern {
  const base = new URL(MEDIA_BASE_URL);
  const prefix = base.pathname.replace(/\/$/, "");
  return {
    protocol: base.protocol.replace(":", "") as "http" | "https",
    hostname: base.hostname,
    pathname: `${prefix}/**`,
  };
}

const nextConfig: NextConfig = {
  // standalone кладёт в образ только реально нужные файлы вместо всего node_modules.
  output: "standalone",
  poweredByHeader: false,
  // Слэш на конце снимает middleware, а не Next.js. Собственный 308 Next
  // срабатывает раньше middleware, и старый адрес со слэшем уходил
  // бы 308-м на форму без слэша и только потом 301-м на новый адрес. Цепочки
  // переходов запрещены стандартом проекта, поэтому нормализация перенесена
  // туда, где она может случиться *после* поиска правила переезда.
  skipTrailingSlashRedirect: true,
  compress: true,
  // Кэш инкрементальной отрисовки — в Redis, а не в слое контейнера.
  //
  // По умолчанию он лежит в памяти процесса и на диске образа, то есть умирает
  // при каждой пересборке. Заранее собраны только сто самых свежих статей
  // (`generateStaticParams` ограничен намеренно), поэтому после развёртывания
  // весь остальной каталог отрисовывался бы заново — каждая страница с
  // обращением к самому дорогому запросу в системе. Общий кэш заодно снимает
  // запрет на второй экземпляр фронтенда.
  cacheHandler: process.env.REDIS_URL
    ? require.resolve("./cache-handler.js")
    : undefined,
  // Небольшой кэш в памяти остаётся: он гасит повторные обращения внутри
  // одного процесса, не заменяя общий.
  cacheMaxMemorySize: process.env.REDIS_URL ? 16 * 1024 * 1024 : undefined,
  images: {
    formats: ["image/avif", "image/webp"],
    // Разрешённый источник картинок выводится из настройки хранилища, а не
    // задаётся именем домена.
    //
    // Зашитый `cdn.shakhbanov.org` не существовал в DNS вовсе, а файлы лежали
    // на адресе из `S3_PUBLIC_BASE_URL`. Оптимизатор Next отказывался брать
    // чужой хост — и каждый аватар показывался значком сломанной картинки, при
    // том что сам файл отдавался публично и с правильным типом.
    //
    // Путь тоже входит в правило: базовый адрес указывает на конкретный бакет,
    // и без него оптимизатор соглашался бы проксировать любой бакет того же
    // провайдера — то есть работал бы открытым прокси для чужих картинок.
    remotePatterns: [mediaPattern()],
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          // Дублируют заголовки прокси намеренно: приложение не должно
          // зависеть от того, что перед ним кто-то стоит.
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          // `same-origin-allow-popups`: окно входа Яндекс ID и VK ID открывает
          // наша страница, и `same-origin` обрывал его связь с формой — токен
          // не доходил. Чужие окна до вкладки по-прежнему не дотягиваются.
          { key: "Cross-Origin-Opener-Policy", value: "same-origin-allow-popups" },
          { key: "Cross-Origin-Resource-Policy", value: "same-origin" },
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
        ],
      },
      {
        // Страница, принимающая токен Яндекс ID, — сама всплывающее окно.
        // Она приходит с домена Яндекса и передаёт токен через
        // `window.opener`; любой строгий COOP на ней эту связь обрывает.
        source: "/oauth/yandex",
        headers: [{ key: "Cross-Origin-Opener-Policy", value: "unsafe-none" }],
      },
      {
        // Сервис-воркер push. Браузер сверяет его с сетью сам, но промежуточный
        // кэш отдал бы прежнюю версию, и исправление обработчика уведомлений
        // доезжало бы до читателей сутками. Своя политика строже страничной:
        // воркеру не нужно ничего, кроме своего же API.
        source: "/sw.js",
        headers: [
          { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
          {
            key: "Content-Security-Policy",
            value: "default-src 'none'; connect-src 'self'; img-src 'self'",
          },
        ],
      },
    ];
  },
};

export default nextConfig;
