"use client";

import { useCallback, useState, useTransition } from "react";

import { browserLocale } from "@/shared/lib/browser-locale";
import { countComment } from "@/shared/lib/userText";
import type { ToastTone } from "@/shared/ui/Toast";

/** Столько же, сколько `comment_max_chars` на бэкенде. */
export const MAX_COMMENT_CHARS = 2000;

export type SubmitLabels = {
  /** Редкий случай: автопроверка не сработала, комментарий ждёт человека. */
  sent: string;
  /** Обычный случай: проверен и уже виден читателям. */
  published: string;
  sendFailed: string;
  tooLong: string;
};

type ApiError = { error?: { code?: string; message?: string } };
type Submitted = { id: string; status: string };

type Draft = {
  body: string;
  parentId?: string | null;
  attachmentIds?: string[];
};

/**
 * Отправка комментария и разбор ответа модерации.
 *
 * Хук общий для блока под статьёй и для страницы обсуждения: у них разная
 * вёрстка, но одинаковые правила отправки, и расходиться этим правилам
 * нельзя — иначе одна из двух форм рано или поздно начнёт показывать отказ
 * иначе, чем другая.
 *
 * Отказ модерации приходит с причиной в теле ответа и показывается как есть:
 * читателю нужно понимать, что именно исправить, а «не удалось отправить»
 * не объясняет ничего.
 */
export function useCommentSubmit(postId: string, labels: SubmitLabels) {
  const [toast, setToast] = useState<{ text: string; tone: ToastTone } | null>(null);
  const [isPending, startTransition] = useTransition();

  const dismiss = useCallback(() => setToast(null), []);

  const submit = useCallback(
    ({ body, parentId = null, attachmentIds = [] }: Draft, onSent: () => void) => {
      // Длину проверяем до запроса: сервер откажет по тем же правилам, но
      // ходить за этим по сети незачем.
      if (countComment(body) > MAX_COMMENT_CHARS) {
        setToast({ text: labels.tooLong, tone: "error" });
        return;
      }

      startTransition(async () => {
        try {
          // Комментарий принадлежит языковой версии, на которой написан.
          const response = await fetch(`/api/v1/posts/${postId}/comments?locale=${browserLocale()}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              body_md: body,
              parent_id: parentId,
              attachment_ids: attachmentIds,
            }),
          });

          if (!response.ok) {
            // Отказ модерации приходит с причиной в теле; она и уходит в
            // уведомление, потому что «не удалось отправить» не объясняет,
            // что именно исправить.
            const problem = (await response.json().catch(() => ({}))) as ApiError;
            setToast({ text: problem.error?.message ?? labels.sendFailed, tone: "error" });
            return;
          }

          // Проверенный комментарий уже виден на странице, непроверенный ждёт
          // модератора. Обещать одно вместо другого нельзя.
          const created = (await response.json().catch(() => ({}))) as Partial<Submitted>;
          onSent();
          setToast({
            text: created.status === "approved" ? labels.published : labels.sent,
            tone: "success",
          });
        } catch {
          setToast({ text: labels.sendFailed, tone: "error" });
        }
      });
    },
    [postId, labels.sent, labels.published, labels.sendFailed, labels.tooLong],
  );

  return { submit, toast, dismiss, isPending };
}
