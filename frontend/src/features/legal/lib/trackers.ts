/**
 * Категории необязательной обработки и сторонние сервисы, которые сайт умеет
 * подключать.
 *
 * Собственная статистика и рекомендации есть всегда, поэтому категория
 * «аналитика» спрашивается всегда: история чтения гостя по идентификатору в
 * cookie — персональные данные, и для неё нужно согласие (письмо
 * Роскомнадзора от 26.06.2024 № 08-242780 о метрических программах).
 *
 * Сервис включается переменной окружения, а не правкой кода: ключ пуст —
 * нет ни скрипта, ни записи в политике содержимого; ключ появился — в тот же
 * запрос сайт расширяет CSP и загружает скрипт (счётчики — после согласия на
 * категорию).
 *
 * Google Tag Manager и Google Analytics 4 в нём подключены решением владельца
 * от 09.10.2026 (D-12 стратегии поиска): это трансграничная передача в США,
 * и уведомление Роскомнадзора по статье 12 152-ФЗ подаётся до включения
 * ключа на боевом хосте (docs/legal/README.md, раздел 6).
 */

/**
 * Категория необязательных cookie. Строго необходимые (сессия входа,
 * проверка «я не робот») в выбор не входят: без них сайт не работает, и
 * согласие на них не спрашивается.
 */
export type ConsentCategory = "analytics" | "advertising";

export const CONSENT_CATEGORIES: readonly ConsentCategory[] = ["analytics", "advertising"];

export type TrackerId = "metrika" | "gtm" | "rsya";

type CspDirective = "script" | "style" | "connect" | "img" | "media" | "font" | "frame";

type CspSources = Record<CspDirective, readonly string[]>;

const NO_SOURCES: CspSources = { script: [], style: [], connect: [], img: [], media: [], font: [], frame: [] };

type TrackerSpec = {
  /**
   * Категория, на которую нужно согласие; `null` — сервис работает без
   * отдельного выбора читателя (решение владельца, см. РСЯ ниже).
   */
  category: ConsentCategory | null;
  /** Переменная окружения с ключом сервиса; пустая — сервис выключен. */
  env: string;
  /** Что сервису нужно разрешить в политике содержимого. */
  csp: CspSources;
};

/**
 * Источники взяты из документации сервисов: Метрика — «Использование
 * Content Security Policy»; Google — «Use a Content Security Policy» для
 * Tag Manager и GA4 без рекламных функций; РСЯ — «Размещение рекламы на
 * сайтах с CSP» (сверено 09.10.2026). Вебвизор выключен (Y-02), поэтому
 * `frame-src` Метрике не нужен.
 */
const TRACKERS: Record<TrackerId, TrackerSpec> = {
  metrika: {
    category: "analytics",
    env: "METRIKA_COUNTER_ID",
    csp: {
      ...NO_SOURCES,
      script: ["https://mc.yandex.ru", "https://yastatic.net"],
      connect: ["https://mc.yandex.ru", "https://mc.yandex.com"],
      img: ["https://mc.yandex.ru", "https://mc.yandex.com"],
    },
  },
  // Контейнер GTM — загрузчик: что именно он запустит, задаётся в его
  // интерфейсе, а не здесь. Политика пускает ровно GA4 без рекламных функций
  // (Google Signals и Ads выключены, `ad_storage` отклонён режимом согласия),
  // поэтому тег, которому нужны другие хосты, будет остановлен браузером —
  // это и есть граница того, что вправе делать контейнер. `frame-src` нужен
  // режиму предварительного просмотра контейнера.
  gtm: {
    category: "analytics",
    env: "GTM_CONTAINER_ID",
    csp: {
      ...NO_SOURCES,
      script: ["https://www.googletagmanager.com"],
      connect: [
        "https://www.googletagmanager.com",
        "https://*.google-analytics.com",
        "https://*.analytics.google.com",
        "https://*.google.com",
      ],
      img: ["https://www.googletagmanager.com", "https://*.google-analytics.com"],
      frame: ["https://www.googletagmanager.com"],
    },
  },
  // Реклама показывается без отдельного согласия: решение владельца от
  // 09.10.2026 — показ объявлений на собственном сайте не рассылка и не
  // требует выбора читателя. Правовая оценка этого — в docs/legal/README.md,
  // раздел «Требует юридической проверки». Скрипт сети грузит сам рекламный
  // блок (`AdSlot`) и только на странице, где блок есть.
  //
  // Сеть показывает объявления с десятка хостов Яндекса и Adfox, и их состав
  // меняется без предупреждения, поэтому здесь маски, а не перечень. Хосты
  // `yandex.com` справка называет без поддоменов, но загрузчик сети сам
  // запускает счётчик партнёра на `mc.yandex.com` — это видно только в
  // браузере (проверено 09.10.2026), поэтому маска шире справки. Его же
  // веб-сокет `wss://mc.yandex.com/solid.ws` и фрейм `mc.yandex.com` — запись
  // сеанса — закрыты намеренно: вебвизор на сайте запрещён (Y-02), и показ
  // объявлений от них не зависит.
  rsya: {
    category: null,
    env: "RSYA_BLOCK_ID",
    csp: {
      script: ["https://yandex.ru", "https://*.yandex.ru", "https://yastatic.net", "https://*.adfox.ru"],
      style: ["https://yastatic.net", "https://*.adfox.ru"],
      connect: [
        "https://yandex.ru",
        "https://*.yandex.ru",
        "https://yandex.com",
        "https://*.yandex.com",
        "https://*.yandex.net",
        "https://yastatic.net",
        "https://*.adfox.ru",
      ],
      img: [
        "https://yandex.ru",
        "https://*.yandex.ru",
        "https://yandex.com",
        "https://*.yandex.com",
        "https://*.yandex.net",
        "https://*.adfox.ru",
      ],
      media: ["https://yastatic.net", "https://*.yandex.ru", "https://*.yandex.net", "https://*.adfox.ru"],
      font: ["https://yastatic.net"],
      frame: [
        "https://yandexadexchange.net",
        "https://*.yandexadexchange.net",
        "https://yastatic.net",
        "https://*.yandex.ru",
        "https://*.adfox.ru",
      ],
    },
  },
};

/** Подключённые сервисы и их ключи. Сериализуемо: уходит в клиент пропсом. */
export type TrackerConfig = Partial<Record<TrackerId, string>>;

/** Ключ считается заданным, только если он из латиницы, цифр и дефисов, как у всех трёх сервисов. */
const KEY = /^[A-Za-z0-9-]{1,40}$/;

/** Конфигурация из окружения: значения, которые не похожи на ключ, отбрасываются. */
export function trackerConfig(env: Record<string, string | undefined>): TrackerConfig {
  const config: TrackerConfig = {};
  for (const id of Object.keys(TRACKERS) as TrackerId[]) {
    const value = env[TRACKERS[id].env]?.trim() ?? "";
    if (KEY.test(value)) config[id] = value;
  }
  return config;
}

/** Категория согласия сервиса; `null` — сервис работает без выбора читателя. */
export function trackerCategory(id: TrackerId): ConsentCategory | null {
  return TRACKERS[id].category;
}

/**
 * Категории, о которых есть что спрашивать. «Аналитика» — всегда: в ней
 * собственная статистика чтения и рекомендации. Остальные — только когда
 * подключён сервис, которому нужна именно эта категория.
 */
export function activeCategories(config: TrackerConfig): ConsentCategory[] {
  const ids = Object.keys(config) as TrackerId[];
  return CONSENT_CATEGORIES.filter(
    (category) => category === "analytics" || ids.some((id) => trackerCategory(id) === category),
  );
}

const DIRECTIVES = Object.keys(NO_SOURCES) as CspDirective[];

/** Дополнения к CSP для подключённых сервисов; пустые строки — сервисов нет. */
export function trackerCsp(config: TrackerConfig): Record<CspDirective, string> {
  const ids = Object.keys(config) as TrackerId[];
  const extra = {} as Record<CspDirective, string>;
  for (const directive of DIRECTIVES) {
    const sources = new Set(ids.flatMap((id) => TRACKERS[id].csp[directive]));
    extra[directive] = sources.size === 0 ? "" : ` ${[...sources].join(" ")}`;
  }
  return extra;
}
