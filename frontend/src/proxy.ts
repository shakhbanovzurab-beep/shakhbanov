import { NextResponse, type NextRequest } from "next/server";

import { trackerConfig, trackerCsp } from "@/features/legal/lib/trackers";
import { INTERNAL_ADMIN, adminPath } from "@/shared/lib/admin-path";
import { IS_MULTILINGUAL } from "@/shared/lib/locales";
import { THEME_SCRIPT_HASH } from "@/shared/lib/theme-script";
import { findRedirect, normalizePath } from "@/shared/lib/redirects";

/**
 * Одноразовое число для политики содержимого, языковые префиксы и секретный
 * путь админки.
 *
 * Русская версия живёт в корне, английская — под `/en`. Переписывание
 * оставляет один набор страниц, но даёт версиям разные адреса: без этого
 * hreflang в карте сайта указывал бы на несуществующие URL.
 *
 * Админка доступна по адресу из ADMIN_PATH, а прямой `/admin` отвечает 404.
 * Это скрывает панель от сканеров и не светит её в логах и Referer, но
 * аутентификацию не заменяет: роль всё равно проверяется на каждом запросе
 * и бэкендом, и серверным layout админки.
 */
const EN_PREFIX = "/en";

/**
 * Origin хранилища медиа — для политики содержимого.
 *
 * Читается из той же переменной, что и `remotePatterns` в `next.config.ts`:
 * адрес хранилища задаётся один раз на весь стенд. Пока здесь стоял вшитый
 * домен, а переменная указывала на другой, получалось незаметное расхождение:
 * хранилище отдавало картинку с кодом 200, оптимизатор `next/image` её
 * пропускал (он ходит с того же origin), а прямой `<img>` в тексте статьи
 * браузер резал по `img-src` — и на месте иллюстрации оставалась пустая рамка
 * без единой ошибки в сети.
 *
 * В политику идёт только origin: путь до бакета в `img-src` не учитывается.
 */
const MEDIA_FALLBACK = "https://cdn.shakhbanov.org";

function mediaOrigin(): string {
  try {
    return new URL(process.env.NEXT_PUBLIC_MEDIA_BASE_URL ?? MEDIA_FALLBACK).origin;
  } catch {
    // Разбор адреса стоит на пути каждого запроса: исключение здесь уронило бы
    // весь сайт, а не одну картинку. Кривое значение переменной — ошибка
    // настройки стенда, и она честнее проявится незагруженной иллюстрацией,
    // чем пятисоткой на любой странице.
    return MEDIA_FALLBACK;
  }
}

const MEDIA_ORIGIN = mediaOrigin();

/** Адрес фрейма вывода лаборатории: у него своя политика содержимого. */
const LAB_FRAME = "/lab/frame";
/** Страница, принимающая токен кнопки Яндекс ID: у неё тоже своя политика. */
const YANDEX_TOKEN_PAGE = "/oauth/yandex";

/**
 * Фирменные кнопки входа. Яндекс ID грузит клиент кнопки с `yastatic.net`,
 * спрашивает его версию у `autofill.yandex.ru` и рисует кнопку во фрейме
 * оттуда же; VK ID One Tap рисуется во фрейме `id.vk.ru` и туда же шлёт
 * статистику. Скрипты при `'strict-dynamic'` проходят и без списка хостов —
 * их вставляет доверенный код формы, — а `yastatic.net` в списке нужен
 * браузерам, которые `'strict-dynamic'` не знают.
 */
const SIGN_IN_SCRIPT = " https://yastatic.net";
const SIGN_IN_FRAMES = " https://autofill.yandex.ru https://id.vk.ru";
const LOCALE_HEADER = "x-locale";
/** Заголовок, которым число доезжает до отрисовки страницы. */
const NONCE_HEADER = "x-nonce";

/**
 * Разделы, где последний сегмент адреса — слаг.
 *
 * Слаг канонически строчный. Адрес с заглавными приходит из писем, которые
 * капитализируют ссылки, из копипасты и с чужих страниц; раньше такой адрес
 * доходил до API, получал 422 на несовпадение шаблона пути и превращался в
 * 500. Пятисотка давит краулинг и, в отличие от 404, не убирает адрес из
 * индекса, поэтому регистр исправляется редиректом до всякой логики.
 */
const SLUG_SECTIONS = ["/blog", "/news", "/category", "/tag", "/series", "/author"];

/** Адрес с заглавными буквами в слаге, приведённый к строчному виду. */
function canonicalCase(pathname: string): string | null {
  const section = SLUG_SECTIONS.find(
    (item) => pathname === item || pathname.startsWith(`${item}/`),
  );
  if (!section) return null;
  const lowered = pathname.toLowerCase();
  return lowered === pathname ? null : lowered;
}

/** Совпадает ли путь с префиксом целиком или как сегмент. */
function matches(pathname: string, prefix: string): boolean {
  return pathname === prefix || pathname.startsWith(`${prefix}/`);
}

/**
 * Постоянный переход по точному адресу.
 *
 * Location проставляется заголовком вручную, а не через
 * `NextResponse.redirect`. При включённом `skipTrailingSlashRedirect` Next
 * переносит форму завершающего слэша исходного запроса на адрес назначения:
 * `/blog/` уходил 308-м сам на себя — бесконечный цикл, — а переезд вёл на
 * `/blog/gradientnyy-spusk/`, который требовал ещё одного перехода. Сырой
 * заголовок мимо этой нормализации даёт ровно тот адрес, который назначен.
 */
function moveTo(request: NextRequest, pathname: string, status: 301 | 308): NextResponse {
  const url = new URL(request.url);
  url.pathname = pathname;
  return new NextResponse(null, { status, headers: { Location: url.toString() } });
}

/**
 * Переезд со старой платформы: один переход со старого адреса на новый.
 *
 * Стоит до всего остального, потому что цепочки переходов запрещены. Next.js
 * по умолчанию сам отвечает 308 на адрес с завершающим слэшем — и делает это
 * *раньше* middleware, поэтому `/gradientnyy-spusk/` уходил бы 308-м на форму
 * без слэша и только потом 301-м на новый адрес. Отсюда
 * `skipTrailingSlashRedirect` в next.config: нормализацию слэша middleware
 * берёт на себя и выполняет её после поиска правила, а не до.
 *
 * `410` там, где эквивалента нет: массовый 301 на главную поисковик читает
 * как мягкую 404 и накопленный вес всё равно теряет.
 */
async function migrated(request: NextRequest, pathname: string): Promise<NextResponse | null> {
  const rule = await findRedirect(pathname);
  if (rule === null) return null;
  if (rule.status === 410 || rule.new_path === null) {
    return new NextResponse(null, { status: 410 });
  }
  // Строка запроса не переносится: правило ведёт на конкретный документ, а
  // метки кампаний и параметры старой платформы на новом адресе значения
  // не имеют и только плодили бы его варианты в индексе.
  const url = new URL(request.url);
  url.pathname = rule.new_path;
  url.search = "";
  return new NextResponse(null, { status: 301, headers: { Location: url.toString() } });
}

/**
 * Политика содержимого страницы с одноразовым числом.
 *
 * Прежняя политика жила в режиме отчётов и не собрала ни одного отчёта: стенд
 * закрыт от индексации, живого трафика на нём нет, и план «накопим отчёты и
 * включим» не мог состояться никогда. Хуже того, она требовала
 * `'unsafe-inline'` в script-src — то есть не остановила бы ту самую XSS, ради
 * которой писалась.
 *
 * Число выдаётся здесь и на каждый запрос новое. Next подставляет его во все
 * свои инлайновые теги — а их на странице статьи двадцать шесть, — и
 * `'unsafe-inline'` становится не нужен. `'strict-dynamic'` разрешает
 * подгрузку кода, который загрузил уже доверенный скрипт: без него разбиение
 * бандла на части сломало бы страницу.
 */
function contentSecurityPolicy(nonce: string): string {
  const development = process.env.NODE_ENV === "development";
  // Хосты счётчиков и рекламы — только у подключённых сервисов. Пока ключи
  // пусты, политика та же, что была: наружу пускается один Turnstile. Сами
  // скрипты счётчиков грузятся после согласия читателя (`TrackerScripts`),
  // рекламы — рекламным блоком; политика лишь не мешает им.
  const trackers = trackerCsp(trackerConfig(process.env));
  return [
    "default-src 'self'",
    // 'unsafe-eval' нужен только разработке: React пользуется eval, чтобы
    // восстанавливать серверные стеки ошибок в браузере.
    // Отпечаток скрипта темы стоит рядом с числом намеренно: скрипт один и тот
    // же на каждой странице, и разрешать его отпечатком дешевле, чем читать
    // заголовок запроса в макете — чтение делало динамической каждую страницу
    // под ним. При 'strict-dynamic' отпечатки и числа продолжают действовать,
    // игнорируются только источники по хосту.
    //
    // Домен Cloudflare указан ровно ради обратного случая: браузер, не знающий
    // 'strict-dynamic', пропускает незнакомое слово и остаётся со списком
    // хостов. Без домена в списке он резал скрипт Turnstile, и проверка «я не
    // робот» не появлялась — в старых webview внутри мессенджеров это видно до
    // сих пор. Там, где 'strict-dynamic' понимают, эта запись просто не читается.
    `script-src 'self' 'nonce-${nonce}' '${THEME_SCRIPT_HASH}' 'strict-dynamic' https://challenges.cloudflare.com${SIGN_IN_SCRIPT}${trackers.script}${development ? " 'unsafe-eval'" : ""}`,
    // Инлайновые стили расставляет сам Next при гидратации; снять их можно
    // только вместе с отказом от них.
    `style-src 'self' 'unsafe-inline'${trackers.style}`,
    `img-src 'self' data: blob: ${MEDIA_ORIGIN}${trackers.img}`,
    // Озвучка статьи лежит в том же хранилище, что и картинки, и без этой
    // строки `default-src 'self'` резал бы её молча: элемент `audio` не
    // сообщает об отказе ничем, кроме записи в консоли, и кнопка «Слушать»
    // просто не начинала бы играть.
    `media-src 'self' ${MEDIA_ORIGIN}${trackers.media}`,
    `font-src 'self' data:${trackers.font}`,
    // Хранилища в `connect-src` нет намеренно: единственное, что проигрыватель
    // читает через `fetch`, — лента меток озвучки, и она отдаётся своим API
    // как раз затем, чтобы не зависеть от настройки CORS на чужом домене.
    `connect-src 'self' https://challenges.cloudflare.com${SIGN_IN_FRAMES}${trackers.connect}`,
    // Свои фреймы — это вывод лаборатории: график и виджет открываются в
    // документе `/lab/frame` со своей, более строгой политикой.
    `frame-src 'self' https://challenges.cloudflare.com${SIGN_IN_FRAMES}${trackers.frame}`,
    // Сервис-воркер push-уведомлений (`/sw.js`). Без явной директивы
    // регистрация падала бы на `script-src`: при 'strict-dynamic' источник
    // 'self' там не читается, а числа у регистрации воркера быть не может.
    "worker-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'self'",
    "upgrade-insecure-requests",
    "report-uri /csp-report",
  ].join("; ");
}

/** Ответ с политикой содержимого и переданным дальше числом. */
function withPolicy(response: NextResponse, nonce: string): NextResponse {
  response.headers.set("Content-Security-Policy", contentSecurityPolicy(nonce));
  return response;
}

export async function proxy(request: NextRequest): Promise<NextResponse> {
  const { pathname } = request.nextUrl;

  // Фрейм вывода отдаёт свою политику сам, и она строже страничной. Общая
  // политика запрещает сторонние скрипты — то есть ровно то, ради чего этот
  // документ и существует: plotly, bokeh и менеджер виджетов грузятся с CDN.
  if (pathname === LAB_FRAME || pathname === YANDEX_TOKEN_PAGE) return NextResponse.next();
  const secret = adminPath();
  const nonce = crypto.randomUUID().replaceAll("-", "");

  // Прямой /admin закрыт, когда настроен секретный путь: иначе скрывать нечего.
  if (secret !== INTERNAL_ADMIN && matches(pathname, INTERNAL_ADMIN)) {
    return withPolicy(
      NextResponse.rewrite(new URL("/404-not-found", request.url), forward(request, nonce)),
      nonce,
    );
  }

  if (secret !== INTERNAL_ADMIN && matches(pathname, secret)) {
    const url = request.nextUrl.clone();
    url.pathname = `${INTERNAL_ADMIN}${pathname.slice(secret.length)}`;
    return withPolicy(NextResponse.rewrite(url, forward(request, nonce)), nonce);
  }

  const moved = await migrated(request, pathname);
  if (moved !== null) return moved;

  // Слэш на конце и регистр слага правятся **одним** переходом.
  //
  // Слэш снимается здесь, а не Next.js: его собственный 308 сработал бы раньше
  // и превратил бы любой переезд в цепочку. По той же причине регистр считается
  // не от исходного пути, а от уже подрезанного: раздельные проверки давали на
  // `/blog/Gradient-Descent/` сперва 308 на `/blog/Gradient-Descent`, а потом,
  // отдельным запросом, 301 на строчную форму — ровно та цепочка из двух
  // переходов, которую запрещает стандарт проекта.
  const trimmed = normalizePath(pathname);
  const canonical = canonicalCase(trimmed) ?? trimmed;
  if (canonical !== pathname) {
    // 308, когда изменился слэш: он сохраняет метод запроса. Чистая правка
    // регистра остаётся 301-й — так этот переход и проиндексирован.
    return moveTo(request, canonical, trimmed === pathname ? 301 : 308);
  }

  // Английский префикс живёт только пока английский язык включён. Без
  // переводов `/en/*` отдавал бы русский текст, объявляя его английским;
  // без переписывания он просто не совпадает ни с одним маршрутом и
  // становится честной 404.
  if (IS_MULTILINGUAL && matches(pathname, EN_PREFIX)) {
    const url = request.nextUrl.clone();
    url.pathname = pathname.slice(EN_PREFIX.length) || "/";
    return withPolicy(NextResponse.rewrite(url, forward(request, nonce, "en")), nonce);
  }

  return withPolicy(NextResponse.next(forward(request, nonce)), nonce);
}

/**
 * Заголовки запроса, доезжающие до отрисовки: число и, при нужде, язык.
 *
 * Пришедший снаружи `x-locale` срезается всегда. Язык — это адрес (D-04), и
 * ставит его только этот прокси, разобрав префикс. Иначе запрос к `/blog/x`
 * с подложенным `x-locale: en` получил бы английскую отрисовку под русским
 * адресом — а такой ответ кэш сохранил бы для всех читателей.
 */
function forward(
  request: NextRequest,
  nonce: string,
  locale?: string,
): { request: { headers: Headers } } {
  const headers = new Headers(request.headers);
  headers.set(NONCE_HEADER, nonce);
  headers.delete(LOCALE_HEADER);
  if (locale) headers.set(LOCALE_HEADER, locale);
  return { request: { headers } };
}

export const config = {
  // Статика, служебные пути и API мимо middleware не проходят зря.
  matcher: ["/((?!_next/static|_next/image|favicon.ico|api/).*)"],
};
