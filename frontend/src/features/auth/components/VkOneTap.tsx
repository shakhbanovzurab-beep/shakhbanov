"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";

import { startOAuth } from "@/features/account/api/client";
import type { OAuthCodeGrant } from "@/features/auth/api/client";
import {
  slotClass,
  type ButtonVariant,
} from "@/features/auth/lib/button-variant";
import {
  WIDGET_TIMEOUT_MS,
  hasWidget,
  pageTheme,
} from "@/features/auth/lib/yandex-suggest";
import type { OAuthStart } from "@/shared/api/account-types";
import type { Locale } from "@/shared/api/types";

type VkOneTapProps = {
  clientId: string;
  locale: Locale;
  next: string;
  /** Широкая кнопка с подписью или квадратный знак (`icon`) на телефоне. */
  variant: ButtonVariant;
  /** Читатель вошёл в VK ID: код, который обменяет сервер. */
  onCode: (grant: OAuthCodeGrant) => void;
  /** SDK не загрузился или виджет сообщил об ошибке. */
  onUnavailable: () => void;
};

type OneTapPayload = { code: string; device_id: string; state?: string };

/** SDK загружен и поход начат: можно ставить кнопку. */
type Ready = {
  sdk: typeof import("@vkid/sdk");
  flow: OAuthStart;
};

/**
 * Фирменная кнопка VK ID One Tap из официального SDK (`@vkid/sdk`).
 *
 * Вошедшему в VK на этом устройстве кнопка предлагает «Продолжить как Имя»
 * — вход в одно нажатие. Код при этом обменивает наш сервер, а не браузер:
 * перед отрисовкой форма берёт у сервера `state` и отпечаток PKCE
 * (`/oauth/vk/start`), а `code_verifier` остаётся в его cookie. SDK
 * загружается отдельным куском и только на форме входа.
 *
 * Код израсходует поход. Кнопку с новым походом ставит заново родитель —
 * сменой `key` после неудачного входа, и только после ответа сервера: новый
 * поход раньше перезаписал бы cookie, по которой сервер ещё сверяет код.
 */
export function VkOneTap({
  clientId,
  locale,
  next,
  variant,
  onCode,
  onUnavailable,
}: VkOneTapProps) {
  const container = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState<Ready | null>(null);
  const deliver = useEffectEvent(onCode);
  const giveUp = useEffectEvent(onUnavailable);

  useEffect(() => {
    let active = true;
    Promise.all([import("@vkid/sdk"), startOAuth("vk", next)])
      .then(([sdk, flow]) => {
        if (active) setReady({ sdk, flow });
      })
      .catch(() => {
        if (active) giveUp();
      });
    return () => {
      active = false;
    };
  }, [next]);

  useEffect(() => {
    const target = container.current;
    if (ready === null || target === null) return;
    const { sdk: VKID, flow } = ready;
    VKID.Config.init({
      app: Number(clientId),
      redirectUrl: flow.redirect_uri,
      state: flow.state,
      codeChallenge: flow.code_challenge,
      scope: "vkid.personal_info email",
      responseMode: VKID.ConfigResponseMode.Callback,
      source: VKID.ConfigSource.LOWCODE,
    });
    const failed = () => giveUp();
    const signedIn = (payload: OneTapPayload) =>
      deliver({
        code: payload.code,
        device_id: payload.device_id,
        state: payload.state ?? flow.state,
      });
    const widget = new VKID.OneTap();
    widget.render({
      container: target,
      scheme: pageTheme() === "dark" ? VKID.Scheme.DARK : VKID.Scheme.LIGHT,
      lang: locale === "en" ? VKID.Languages.ENG : VKID.Languages.RUS,
      // Ширина, равная высоте, — кнопка-иконка VK ID: SDK сам убирает подпись.
      styles:
        variant === "icon"
          ? { height: 44, width: 44, borderRadius: 12 }
          : { height: 44, borderRadius: 22 },
    });
    widget.on(VKID.WidgetEvents.ERROR, failed);
    widget.on(VKID.OneTapInternalEvents.LOGIN_SUCCESS, signedIn);
    const deadline = window.setTimeout(() => {
      if (!hasWidget(target)) giveUp();
    }, WIDGET_TIMEOUT_MS);
    return () => {
      window.clearTimeout(deadline);
      widget.off(VKID.WidgetEvents.ERROR, failed);
      widget.off(VKID.OneTapInternalEvents.LOGIN_SUCCESS, signedIn);
      widget.close();
    };
  }, [ready, clientId, locale, variant]);

  return <div ref={container} className={slotClass(variant)} />;
}
