"use client";

import { createContext, useCallback, useContext, useMemo, useState } from "react";

import { Toast, type ToastTone } from "@/shared/ui/Toast";

type Notice = { message: string; tone: ToastTone };
type Notify = (message: string, tone?: ToastTone) => void;

const ToastContext = createContext<Notify | null>(null);

/**
 * Один тост на всё приложение.
 *
 * Компонент `Toast` умеет показать сообщение, но каждый, кому оно нужно,
 * заводил своё состояние и свою разметку — и два одновременных сообщения
 * рисовались друг поверх друга в одном углу. Провайдер держит очередь из
 * одного: следующее сообщение вытесняет предыдущее, а не громоздится на нём.
 */
export function Toaster({
  children,
  closeLabel,
}: {
  children: React.ReactNode;
  closeLabel: string;
}) {
  const [notice, setNotice] = useState<Notice | null>(null);

  const notify = useCallback<Notify>((message, tone = "success") => {
    setNotice({ message, tone });
  }, []);
  const dismiss = useCallback(() => setNotice(null), []);
  const value = useMemo(() => notify, [notify]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <Toast
        message={notice?.message ?? null}
        tone={notice?.tone ?? "success"}
        onDismiss={dismiss}
        closeLabel={closeLabel}
      />
    </ToastContext.Provider>
  );
}

/**
 * Показать сообщение.
 *
 * Вне провайдера возвращает пустышку намеренно: компонент кабинета, вынесенный
 * на страницу без `Toaster`, должен работать без тоста, а не падать.
 */
export function useToast(): Notify {
  const notify = useContext(ToastContext);
  return notify ?? noop;
}

function noop(): void {
  /* тостов на этой странице нет */
}
