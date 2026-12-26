/**
 * Google Tag Manager: загрузка контейнера и события сайта для него.
 *
 * Контейнер грузится только после согласия на «Статистику» — проверку делает
 * `TrackerScripts`. До того на странице нет ни скрипта Google, ни
 * `window.dataLayer`: события сайта ждут в очереди этого модуля и уходят в
 * контейнер сразу за его стартом. Так порядок всегда один — режим согласия,
 * `gtm.js`, события, — и тег GA4 не получит событие раньше собственной
 * настройки.
 *
 * Вариант из кабинета GTM (встроенный скрипт в `<head>` и `<noscript>` с
 * фреймом) не используется: он грузит Google до вопроса о согласии, а
 * встроенный скрипт без номера не пропустила бы политика содержимого.
 */

import type { Locale } from "@/shared/api/types";

import { injectScript } from "./inject-script";

/**
 * События сайта для контейнера. Имя и параметры — договор с настройкой
 * триггеров и переменных в интерфейсе GTM: меняются только вместе с ней.
 */
export type GtmEvent = {
  event: "language_switch";
  from_language: Locale;
  to_language: Locale;
};

type DataLayerEntry = Record<string, unknown> | IArguments;

declare global {
  interface Window {
    dataLayer?: DataLayerEntry[];
  }
}

const waiting: GtmEvent[] = [];
let started = false;

function dataLayer(): DataLayerEntry[] {
  window.dataLayer ??= [];
  return window.dataLayer;
}

/**
 * Команда в формате gtag. Команды согласия Google различает по типу
 * `Arguments`: обычный массив он принял бы за сообщение и молча пропустил.
 */
const gtag = function () {
  // eslint-disable-next-line prefer-rest-params -- формат gtag требует объект arguments, а не массив
  dataLayer().push(arguments);
} as (...command: unknown[]) => void;

/**
 * Режим согласия Google (Consent Mode v2), объявленный до контейнера.
 * Аналитика разрешена — контейнер и грузится только с этим согласием.
 * Рекламные хранилища, передача данных для рекламы и персонализация
 * отклонены всегда: Google Ads на сайте нет, и GA4 не вправе ставить
 * рекламные cookie и связывать посетителя с его аккаунтом Google.
 */
function declareConsent(): void {
  gtag("consent", "default", {
    analytics_storage: "granted",
    ad_storage: "denied",
    ad_user_data: "denied",
    ad_personalization: "denied",
  });
  gtag("set", "ads_data_redaction", true);
}

/** Загружает контейнер один раз за визит и отдаёт ему накопленные события. */
export function loadGtm(container: string): void {
  if (started) return;
  started = true;
  declareConsent();
  dataLayer().push({ "gtm.start": Date.now(), event: "gtm.js" });
  injectScript(`https://www.googletagmanager.com/gtm.js?id=${encodeURIComponent(container)}`);
  for (const event of waiting.splice(0)) dataLayer().push(event);
}

/**
 * Событие для контейнера. Пока контейнера нет (нет согласия или ключа),
 * событие ждёт: согласие, данное на этой же странице, донесёт его, а без
 * согласия оно уйдёт вместе со страницей, никуда не попав.
 */
export function pushGtmEvent(event: GtmEvent): void {
  if (started) dataLayer().push(event);
  else waiting.push(event);
}
