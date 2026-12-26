"use client";

import { useTransition } from "react";

import { startOAuth } from "@/features/account/api/client";
import { ProviderMark, providerTile } from "@/features/auth/components/ProviderMark";
import type { ButtonVariant } from "@/features/auth/lib/button-variant";
import { errorMessage } from "@/shared/api/browser";

type RedirectButtonProps = {
  provider: string;
  /** Подпись целиком: «Войти через Яндекс». */
  label: string;
  next: string;
  /** Иконка — квадратный знак, подпись уходит в `aria-label` и подсказку. */
  variant: ButtonVariant;
  /** Отказ сервера на старте похода. */
  onError: (message: string) => void;
  fallbackMessage: string;
};

/**
 * Вход переходом к провайдеру и обратно — запасной путь.
 *
 * Им входят через провайдеров без фирменной кнопки (Google, GitHub) и через
 * Яндекс и VK ID, когда их SDK не загрузился: блокировщик, запрет сторонних
 * iframe, сеть. Кнопка, которая молча не появилась, хуже простой кнопки.
 */
export function RedirectButton({
  provider,
  label,
  next,
  variant,
  onError,
  fallbackMessage,
}: RedirectButtonProps) {
  const [isPending, startTransition] = useTransition();

  const begin = () => {
    startTransition(async () => {
      try {
        window.location.assign((await startOAuth(provider, next)).url);
      } catch (caught) {
        onError(errorMessage(caught, fallbackMessage));
      }
    });
  };

  // Квадрат провайдера закрывает кнопку целиком — без рамки, как фирменный.
  const tile = variant === "icon" ? providerTile(provider) : null;
  const icon = variant === "icon";
  return (
    <button
      type="button"
      onClick={begin}
      disabled={isPending}
      aria-busy={isPending}
      aria-label={icon ? label : undefined}
      title={icon ? label : undefined}
      className={`flex items-center justify-center gap-2.5 text-[15px] font-semibold transition-[opacity,background-color] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-accent)] disabled:opacity-60 ${
        tile !== null
          ? "size-11 overflow-hidden rounded-[12px] hover:opacity-90"
          : `border border-[var(--color-divider)] hover:bg-[var(--color-surface)] ${icon ? "size-11 rounded-[12px]" : "min-h-11 w-full rounded-full"}`
      }`}
    >
      {tile ?? <ProviderMark provider={provider} />}
      {icon ? null : <span translate="no">{label}</span>}
    </button>
  );
}
