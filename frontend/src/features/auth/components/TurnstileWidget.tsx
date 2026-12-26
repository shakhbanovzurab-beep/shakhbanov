"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

type TurnstileOptions = {
  sitekey: string;
  action: string;
  callback: (token: string) => void;
  "expired-callback": () => void;
  "error-callback": () => void;
  "timeout-callback": () => void;
  theme: "auto";
  language: string;
  /** Виджет сам повторяет неудачную попытку, не дожидаясь читателя. */
  retry: "auto";
  "retry-interval": number;
  /** Протухший токен виджет обновляет сам: форму заполняют дольше пяти минут. */
  "refresh-expired": "auto";
};

type TurnstileApi = {
  render: (container: HTMLElement, options: TurnstileOptions) => string | undefined;
  remove: (widgetId: string) => void;
  reset: (widgetId: string) => void;
};

declare global {
  interface Window {
    turnstile?: TurnstileApi;
    onTurnstileReady?: () => void;
  }
}

const SCRIPT_ID = "cf-turnstile";
const SCRIPT_SRC =
  "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=onTurnstileReady";

/**
 * Сколько ждём ответа Cloudflare, прежде чем признать загрузку неудачной.
 *
 * Ограничение важнее самой цифры. Скрипт живёт на чужом домене, и этот домен
 * бывает недоступен: блокировщик рекламы, корпоративный прокси, оператор
 * связи, просто обрыв. Загрузка без срока в таком случае не заканчивается
 * ничем — обещание висит вечно, виджет не появляется, а кнопка регистрации
 * остаётся заблокированной навсегда и молча. Именно так читатель терял
 * возможность завести аккаунт.
 */
const LOAD_TIMEOUT_MS = 10_000;

/** Повторная попытка виджета после сетевой ошибки. */
const RETRY_INTERVAL_MS = 2_000;

/**
 * Загрузка скрипта — одна на страницу.
 *
 * Обещание общее: виджетов на странице может быть несколько (форма входа,
 * подписка, вопрос автору), а скрипт нужен один. Раньше каждый виджет вешал
 * свой колбэк на `window`, и порядок их вызовов приходилось поддерживать
 * вручную; теперь ждать нечего — все ждут одно обещание.
 */
let loading: Promise<TurnstileApi> | null = null;

function insertScript(): Promise<TurnstileApi> {
  return new Promise<TurnstileApi>((resolve, reject) => {
    // Тег от прошлой неудачи убираем: браузер не грузит его повторно, и
    // оставленный в разметке он молча съедал бы каждую следующую попытку.
    document.getElementById(SCRIPT_ID)?.remove();

    const script = document.createElement("script");
    script.id = SCRIPT_ID;
    script.src = SCRIPT_SRC;
    script.async = true;

    let timer = 0;

    const stop = () => {
      window.clearTimeout(timer);
      script.removeEventListener("load", ready);
      script.removeEventListener("error", fail);
    };

    /**
     * Готовность ловим двумя путями сразу.
     *
     * `onload` в адресе скрипта — то, что обещает Cloudflare, а событие `load`
     * самого тега — страховка на случай, если формат колбэка у них изменится.
     * Сработает любой; лишний вызов безвреден, обещание разрешается однажды.
     */
    const ready = () => {
      if (!window.turnstile) return;
      stop();
      resolve(window.turnstile);
    };

    const fail = () => {
      stop();
      script.remove();
      // Обещание снимаем: следующая попытка должна начинать со свежего тега,
      // а не присоединяться к уже проигранной.
      loading = null;
      reject(new Error("turnstile_unreachable"));
    };

    window.onTurnstileReady = ready;
    script.addEventListener("load", ready);
    script.addEventListener("error", fail);
    timer = window.setTimeout(fail, LOAD_TIMEOUT_MS);

    document.head.append(script);
  });
}

/** Ждёт готовности API Cloudflare, подгружая скрипт при первом обращении. */
function loadTurnstile(): Promise<TurnstileApi> {
  if (window.turnstile) return Promise.resolve(window.turnstile);
  loading ??= insertScript();
  return loading;
}

/** Разрешает повторную загрузку, если скрипт так и не приехал. */
function forgetFailedLoad(): void {
  if (!window.turnstile) loading = null;
}

/** Состояние виджета: чем занят и что показывать читателю. */
type Status = "loading" | "ready" | "failed";

type TurnstileWidgetProps = {
  siteKey: string;
  /** Действие токена; сервер сверяет его с ожидаемым. */
  action: string;
  locale: Locale;
  /** Токен живёт около пяти минут; при истечении приходит пустая строка. */
  onToken: (token: string) => void;
  /** Меняется, когда форму нужно пройти заново: сервер отверг прежний токен. */
  resetKey: number;
};

/**
 * Виджет Cloudflare Turnstile.
 *
 * Скрипт грузится только там, где виджет нужен, и только когда задан site key:
 * это сторонний ресурс, и тянуть его в общий бандл незачем.
 *
 * Всё, что может пойти не так со сторонним скриптом, здесь заканчивается
 * видимым состоянием, а не пустотой: не приехал за отведённый срок, ответил
 * ошибкой, отрисовка бросила исключение — читатель получает объяснение и
 * кнопку «повторить». Молчаливый пустой прямоугольник недопустим: кнопка
 * отправки заблокирована до токена, и без объяснения форма выглядит сломанной.
 */
export function TurnstileWidget({
  siteKey,
  action,
  locale,
  onToken,
  resetKey,
}: TurnstileWidgetProps) {
  const t = getDictionary(locale);
  const container = useRef<HTMLDivElement>(null);
  const [status, setStatus] = useState<Status>("loading");
  // Счётчик ручных попыток. Отдельный от `resetKey`: тот приходит снаружи и
  // означает «токен потрачен», а этот — «читатель просит загрузить заново».
  const [attempt, setAttempt] = useState(0);

  // Колбэк держим в ref: иначе новый обработчик на каждый рендер пересоздавал
  // бы виджет, а с ним и пройденную читателем проверку.
  const emit = useRef(onToken);
  useEffect(() => {
    emit.current = onToken;
  }, [onToken]);

  useEffect(() => {
    const node = container.current;
    if (!node) return;

    let widgetId: string | null = null;
    let cancelled = false;

    setStatus("loading");

    loadTurnstile()
      .then((turnstile) => {
        if (cancelled || !node.isConnected) return;
        // `render` бросает исключение на чужом домене, на неверном ключе и на
        // повторной отрисовке в тот же контейнер. Без перехвата это был бы
        // необработанный отказ обещания и снова пустой прямоугольник.
        widgetId = turnstile.render(node, {
          sitekey: siteKey,
          action,
          callback: (token) => emit.current(token),
          "expired-callback": () => emit.current(""),
          "error-callback": () => emit.current(""),
          "timeout-callback": () => emit.current(""),
          // auto — виджет сам следует теме страницы, включая её переключение.
          theme: "auto",
          language: locale,
          retry: "auto",
          "retry-interval": RETRY_INTERVAL_MS,
          "refresh-expired": "auto",
        }) ?? null;
        setStatus(widgetId === null ? "failed" : "ready");
      })
      .catch(() => {
        if (!cancelled) setStatus("failed");
      });

    return () => {
      cancelled = true;
      if (widgetId !== null) {
        try {
          window.turnstile?.remove(widgetId);
        } catch {
          // Виджет уже снят самим Cloudflare — снимать нечего. Исключение
          // отсюда обрывало бы размонтирование всей формы.
        }
      }
      emit.current("");
    };
  }, [siteKey, action, locale, resetKey, attempt]);

  const retry = useCallback(() => {
    forgetFailedLoad();
    setAttempt((value) => value + 1);
  }, []);

  // Ширина задана явно: виджет живёт в теневом DOM и не даёт контейнеру
  // собственных размеров, поэтому во flex-обёртке он схлопывался в ноль и
  // просто не показывался. 300×65 — размер обычного виджета Cloudflare.
  //
  // Подпись лежит слоем под виджетом, а не перед ним: так появление виджета
  // не сдвигает форму, а место под него занято с первой отрисовки.
  return (
    <div className="relative min-h-[65px] w-[300px]">
      {status === "ready" ? null : (
        <p
          role="status"
          className="absolute inset-0 m-0 flex items-center text-[13px] leading-[1.45] opacity-64"
        >
          {status === "failed" ? (
            <span>
              {t.captchaFailed}{" "}
              <button
                type="button"
                onClick={retry}
                className="underline underline-offset-4"
              >
                {t.captchaRetry}
              </button>
            </span>
          ) : (
            t.captchaLoading
          )}
        </p>
      )}
      <div ref={container} />
    </div>
  );
}
