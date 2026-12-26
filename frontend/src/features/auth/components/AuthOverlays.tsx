"use client";

import { useRouter } from "next/navigation";
import type { ReactNode } from "react";

import { AuthDialog } from "@/features/auth/components/AuthDialog";
import type { Locale } from "@/shared/api/types";

/**
 * Окно поверх страницы, с которой читатель пришёл клиентским переходом.
 *
 * Страница под ним жива — со своей прокруткой и состоянием, — поэтому
 * закрыть окно значит просто шагнуть назад по истории.
 */
export function InterceptedAuthDialog({ locale, children }: { locale: Locale; children: ReactNode }) {
  const router = useRouter();
  return (
    <AuthDialog locale={locale} onClose={() => router.back()}>
      {children}
    </AuthDialog>
  );
}

/**
 * Окно, открытое прямой ссылкой, перезагрузкой или переходом с сервера.
 *
 * Шага назад может не быть вовсе — вкладку открыли сразу на входе, — поэтому
 * закрытие ведёт по адресу, который выбрал сервер (см. `closeTarget`).
 */
export function StandaloneAuthDialog({
  locale,
  closeHref,
  children,
}: {
  locale: Locale;
  closeHref: string;
  children: ReactNode;
}) {
  const router = useRouter();
  return (
    <AuthDialog locale={locale} onClose={() => router.replace(closeHref)}>
      {children}
    </AuthDialog>
  );
}
