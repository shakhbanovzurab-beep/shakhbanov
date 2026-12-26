import { createHash } from "node:crypto";

/**
 * Вспомогательная страница мгновенной авторизации Яндекс ID.
 *
 * Сюда Яндекс возвращает окно входа с токеном во фрагменте адреса, а скрипт
 * `sdk-suggest-token` передаёт его странице с кнопкой через `postMessage` —
 * только на наш origin, другого получателя у сообщения нет. Страница
 * отображается миллисекунды, поэтому в ней нет ничего, кроме двух скриптов.
 *
 * Политика содержимого — своя и строже страничной: код только с
 * `yastatic.net` и одна строка вызова по отпечатку, сеть — только к
 * `autofill.yandex.ru`, за версией клиента. Фрагмент с токеном не уходит ни в
 * журнал сервера (браузер его не отправляет), ни в `Referer`.
 *
 * Документация: https://yandex.ru/dev/id/doc/ru/suggest/script-sdk-suggest-token
 */

const TOKEN_SDK =
  "https://yastatic.net/s3/passport-sdk/autofill/v1/sdk-suggest-token-with-polyfills-latest.js";

/** Вызов, передающий токен странице с кнопкой; origin — адрес сайта. */
export function tokenCall(origin: string): string {
  return `window.YaSendSuggestToken(${JSON.stringify(origin)}, {});`;
}

/** Политика документа: отпечаток вызова считается от того же текста. */
export function tokenPagePolicy(call: string): string {
  const digest = createHash("sha256").update(call).digest("base64");
  return [
    "default-src 'none'",
    `script-src https://yastatic.net 'sha256-${digest}'`,
    "connect-src https://autofill.yandex.ru",
    "frame-src https://autofill.yandex.ru",
    "base-uri 'none'",
    "form-action 'none'",
    "frame-ancestors 'none'",
  ].join("; ");
}

/** Документ целиком: скрипт SDK, затем вызов. */
export function tokenPage(call: string): string {
  return [
    "<!doctype html>",
    '<html lang="ru"><head><meta charset="utf-8">',
    '<meta name="robots" content="noindex, nofollow">',
    "<title>Яндекс ID</title>",
    `<script src="${TOKEN_SDK}"></script>`,
    `</head><body><script>${call}</script></body></html>`,
  ].join("");
}
