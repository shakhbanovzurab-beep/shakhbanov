import "server-only";

import { trackerConfig, type TrackerConfig } from "./trackers";

/**
 * Подключённые счётчики и реклама этого окружения.
 *
 * Читается на каждый запрос, а не на сборке — по той же причине, что ключ
 * Turnstile (`shared/lib/captcha.ts`): включение сервиса — решение, а не
 * выпуск, и вмерзший в разметку пустой ключ пересборкой пришлось бы
 * выковыривать. На тестовом хосте ключи пусты: его посещения не должны
 * попадать в боевой счётчик.
 */
export function siteTrackers(): TrackerConfig {
  return trackerConfig(process.env);
}
