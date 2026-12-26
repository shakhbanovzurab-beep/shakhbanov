"use client";

import { useEffect } from "react";

import { takeWelcome } from "@/features/auth/lib/welcome";
import { useToast } from "@/shared/ui/Toaster";

const CALM = "(prefers-reduced-motion: reduce)";

/**
 * Метка нового читателя, прочитанная один раз на загрузку страницы.
 *
 * Модульная, а не в состоянии компонента: строгий режим разработки монтирует
 * эффект дважды, и первый запуск, сняв метку из хранилища, оставил бы второй
 * без неё. Гасится, только когда приветствие действительно показано.
 */
let pending: boolean | null = null;

/**
 * Приветствие при первом заходе в кабинет после регистрации.
 *
 * Уведомление говорит словами, залп конфетти — праздник поверх него. Тяжёлую
 * часть (рисование) кабинет получает только у нового читателя и только
 * динамическим импортом: остальные заходы в кабинет её не скачивают. Кто
 * просил систему убрать движение, получает одно уведомление.
 */
export function WelcomeConfetti({ message }: { message: string }) {
  const notify = useToast();

  useEffect(() => {
    pending ??= takeWelcome();
    if (!pending) return;

    let cancelled = false;
    let stop: (() => void) | undefined;
    const calm = window.matchMedia(CALM).matches;
    const loading = calm ? Promise.resolve(null) : import("@/features/account/lib/confetti");

    void loading.then((module) => {
      if (cancelled) return;
      pending = false;
      notify(message);
      stop = module?.burst();
    });

    return () => {
      cancelled = true;
      stop?.();
    };
  }, [message, notify]);

  return null;
}
