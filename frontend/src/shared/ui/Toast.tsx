"use client";

import { useEffect } from "react";

/** Через сколько уведомление уходит само. */
const LIFETIME_MS = 7000;

export type ToastTone = "success" | "error";

type ToastProps = {
  message: string | null;
  tone: ToastTone;
  onDismiss: () => void;
  closeLabel: string;
};

/**
 * Уведомление в правом верхнем углу.
 *
 * Сообщения вынесены из формы наружу намеренно: в компактной форме они
 * раздвигали поля и сдвигали кнопку под курсором. В углу они не трогают
 * раскладку и видны на любом шаге.
 *
 * Живёт семь секунд, потом убирается само; закрыть можно и раньше. Тон задаёт
 * не только цвет: успех читается вслух как статус, ошибка — как предупреждение.
 */
export function Toast({ message, tone, onDismiss, closeLabel }: ToastProps) {
  useEffect(() => {
    if (message === null) return;
    const timer = window.setTimeout(onDismiss, LIFETIME_MS);
    return () => window.clearTimeout(timer);
    // Сообщение в зависимостях обязательно: следующее уведомление должно
    // получить полный срок, а не догорать на таймере предыдущего.
  }, [message, onDismiss]);

  if (message === null) return null;

  const accent =
    tone === "error" ? "var(--color-accent)" : "var(--color-accent-2-600)";

  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      aria-live={tone === "error" ? "assertive" : "polite"}
      className="fixed top-[86px] right-5 z-50 flex max-w-[320px] items-start gap-3 rounded-[18px] border border-[var(--color-divider)] bg-[var(--color-bg)] py-3 pr-3 pl-4 text-[13px] leading-[1.45] shadow-[var(--shadow-lg)]"
      style={{ borderLeft: `3px solid ${accent}` }}
    >
      <p className="m-0 flex-1">{message}</p>
      <button
        type="button"
        onClick={onDismiss}
        aria-label={closeLabel}
        className="-mt-0.5 shrink-0 rounded-full px-1 text-[16px] leading-none opacity-64 hover:opacity-100"
      >
        ×
      </button>
    </div>
  );
}
