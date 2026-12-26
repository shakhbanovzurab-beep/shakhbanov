"use client";

import { useEffect, useEffectEvent, useId, useState } from "react";

import {
  WIDGET_TIMEOUT_MS,
  hasWidget,
  loadYandexSuggest,
  pageTheme,
  yandexQuery,
} from "@/features/auth/lib/yandex-suggest";
import { slotClass, type ButtonVariant } from "@/features/auth/lib/button-variant";
import type { Locale } from "@/shared/api/types";

type YandexButtonProps = {
  clientId: string;
  locale: Locale;
  /** Широкая кнопка с подписью или квадратный знак (`icon`) на телефоне. */
  variant: ButtonVariant;
  /** Читатель вошёл в Яндекс ID: токен нашего приложения. */
  onToken: (accessToken: string) => void;
  /** SDK не загрузился или кнопка не встала (блокировщик, запрет iframe). */
  onUnavailable: () => void;
};

/**
 * Фирменная кнопка «Войти с Яндекс ID» из конструктора кнопок Яндекса.
 *
 * Кнопку рисует сам Яндекс в своём iframe: вошедшему в Яндекс на этом
 * устройстве она показывает его имя и портрет — вход в одно нажатие. Наша
 * разметка — только контейнер. Параметры внешнего вида — из конструктора
 * (https://yandex.ru/dev/id/doc/ru/suggest/but-const): основная чёрная
 * кнопка, высота «m», скругление как у остальных кнопок формы.
 *
 * Обещание SDK одноразовое: после закрытого окна или отказа кнопку нужно
 * поставить заново, иначе повторное нажатие ничего не сделает.
 */
export function YandexButton({
  clientId,
  locale,
  variant,
  onToken,
  onUnavailable,
}: YandexButtonProps) {
  // Двоеточия из `useId` недопустимы в id, который SDK ищет как есть.
  const containerId = `ya-id-${useId().replaceAll(":", "")}`;
  const [attempt, setAttempt] = useState(0);
  const deliver = useEffectEvent(onToken);
  const giveUp = useEffectEvent(onUnavailable);

  useEffect(() => {
    let active = true;
    const origin = window.location.origin;
    loadYandexSuggest()
      .then((sdk) =>
        sdk.init(yandexQuery(clientId, origin), origin, {
          view: "button",
          parentId: containerId,
          buttonView: variant === "icon" ? "icon" : "main",
          buttonTheme: pageTheme(),
          // Иконка «xl» — ровно 44×44, как кнопка VK ID рядом; «m» была 36.
          buttonSize: variant === "icon" ? "xl" : "m",
          buttonBorderRadius: variant === "icon" ? 12 : 22,
          buttonIcon: locale === "en" ? "yaEng" : "ya",
        }),
      )
      .then(
        ({ handler }) =>
          handler().then(
            (message) => {
              if (active) deliver(message.access_token);
            },
            () => {
              // Читатель закрыл окно Яндекса: кнопка встаёт заново.
              if (active) setAttempt((value) => value + 1);
            },
          ),
        () => {
          if (active) giveUp();
        },
      );
    const deadline = window.setTimeout(() => {
      if (active && !hasWidget(document.getElementById(containerId))) giveUp();
    }, WIDGET_TIMEOUT_MS);
    return () => {
      active = false;
      window.clearTimeout(deadline);
      document.getElementById(containerId)?.replaceChildren();
    };
  }, [clientId, locale, variant, containerId, attempt]);

  return <div id={containerId} className={slotClass(variant)} />;
}
