/**
 * SDK мгновенной авторизации Яндекс ID — фирменная кнопка «Войти с Яндекс ID».
 *
 * Пакета в npm у него нет: Яндекс раздаёт его скриптом и сам рисует кнопку в
 * своём iframe, поэтому подгружается он только на форме входа и только
 * когда провайдер включён. Скрипт вставляется нашим кодом, а не тегом в
 * разметке: политика содержимого с `'strict-dynamic'` пропускает то, что
 * загрузил уже доверенный скрипт, и отдельное число для него не нужно.
 *
 * Документация: https://yandex.ru/dev/id/doc/ru/suggest/script-sdk-suggest
 */

const SDK_URL =
  "https://yastatic.net/s3/passport-sdk/autofill/v1/sdk-suggest-with-polyfills-latest.js";

/** Адрес вспомогательной страницы, принимающей токен; он же Redirect URI. */
export const YANDEX_TOKEN_PAGE = "/oauth/yandex";

/** Внешний вид кнопки — параметры конструктора кнопок Яндекса. */
export type YandexButtonParams = {
  view: "button";
  parentId: string;
  buttonView: "main" | "additional" | "icon" | "iconBG";
  buttonTheme: "light" | "dark";
  buttonSize: "xs" | "s" | "m" | "l" | "xl" | "xxl";
  buttonBorderRadius: number;
  buttonIcon: "ya" | "yaEng";
};

type OAuthQuery = { client_id: string; response_type: "token"; redirect_uri: string };

/** Что вспомогательная страница передаёт обратно: токен приложения. */
export type YandexTokenMessage = { access_token: string };

type YaAuthSuggest = {
  init: (
    query: OAuthQuery,
    tokenPageOrigin: string,
    params: YandexButtonParams,
  ) => Promise<{ handler: () => Promise<YandexTokenMessage> }>;
};

declare global {
  interface Window {
    YaAuthSuggest?: YaAuthSuggest;
  }
}

let loading: Promise<YaAuthSuggest> | null = null;

/** Загружает SDK один раз на страницу; неудача позволяет попробовать снова. */
export function loadYandexSuggest(): Promise<YaAuthSuggest> {
  if (window.YaAuthSuggest) return Promise.resolve(window.YaAuthSuggest);
  loading ??= new Promise<YaAuthSuggest>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = SDK_URL;
    script.async = true;
    script.onload = () =>
      window.YaAuthSuggest ? resolve(window.YaAuthSuggest) : reject(new Error("no sdk"));
    script.onerror = () => {
      loading = null;
      script.remove();
      reject(new Error("sdk blocked"));
    };
    document.head.append(script);
  });
  return loading;
}

/** Запрос авторизации: токен для нашего приложения уходит на нашу страницу. */
export function yandexQuery(clientId: string, origin: string): OAuthQuery {
  return { client_id: clientId, response_type: "token", redirect_uri: `${origin}${YANDEX_TOKEN_PAGE}` };
}

/** Тема кнопки — по теме сайта, чтобы кнопка не сливалась с фоном. */
export function pageTheme(): "light" | "dark" {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

/**
 * Сколько ждать, пока фирменная кнопка встанет в контейнер. Чужой фрейм,
 * который не загрузился (блокировщик, политика, сеть), не сообщает об этом
 * ничем — без срока читатель смотрел бы на пустое место вместо кнопки.
 */
export const WIDGET_TIMEOUT_MS = 8000;

/** Встала ли кнопка провайдера: SDK кладёт в контейнер свой фрейм. */
export function hasWidget(container: HTMLElement | null): boolean {
  return container?.querySelector("iframe") != null;
}
