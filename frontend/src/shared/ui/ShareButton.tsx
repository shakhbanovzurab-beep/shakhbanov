"use client";

import { useCallback } from "react";

/**
 * Кнопка «поделиться».
 *
 * Использует системное меню там, где оно есть, и молча копирует ссылку там,
 * где его нет: диалог с текстом ссылки был бы лишним шагом.
 */
export function ShareButton({ label }: { label: string }) {
  const share = useCallback(() => {
    const url = window.location.href;
    if (navigator.share) {
      void navigator.share({ url, title: document.title }).catch(() => {
        // Пользователь закрыл системное меню — это не ошибка.
      });
      return;
    }
    void navigator.clipboard?.writeText(url);
  }, []);

  return (
    <button
      type="button"
      onClick={share}
      aria-label={label}
      className="lift grid size-10 place-items-center rounded-full border border-[var(--color-divider)] hover:bg-[var(--color-surface)]"
    >
      <span aria-hidden>↗</span>
    </button>
  );
}
