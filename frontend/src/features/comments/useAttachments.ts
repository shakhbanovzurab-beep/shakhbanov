"use client";

import { useCallback, useState, useTransition } from "react";

import { browserLocale } from "@/shared/lib/browser-locale";
import { formatFileSize } from "@/shared/lib/format";

// Столько же, сколько принимает схема бэкенда: больше он всё равно отклонит.
const MAX_ATTACHMENTS = 5;

export type Attachment = { id: string; name: string; size: string };
type UploadOutcome = { ok: true; file: Attachment } | { ok: false; reason: string };


/**
 * Вложения комментария: загрузка с модерацией, предел числа и причина отказа.
 *
 * Состояние живёт здесь, а форма только показывает чипы и отдаёт
 * идентификаторы вместе с текстом.
 */
export function useAttachments(labels: { tooManyFiles: string; uploadFailed: string }) {
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [isUploading, startUpload] = useTransition();

  const attach = useCallback(
    (files: FileList) => {
      const room = MAX_ATTACHMENTS - attachments.length;
      if (room <= 0) {
        setUploadError(labels.tooManyFiles);
        return;
      }
      // Лишние файлы отсекаются до загрузки: гонять в модерацию то, что всё
      // равно не приложится, — впустую и время, и запросы.
      const accepted = Array.from(files).slice(0, room);
      if (accepted.length < files.length) setUploadError(labels.tooManyFiles);

      startUpload(async () => {
        // Файлы независимы — грузим параллельно, иначе задержки складываются.
        const results = await Promise.all(
          accepted.map(async (file): Promise<UploadOutcome> => {
            const form = new FormData();
            form.append("file", file);
            // purpose=comment обязателен: только под ним сервер заводит строку
            // вложения и возвращает её идентификатор. Без него приезжал лишь
            // ключ в хранилище, а форма отправки ждёт `attachment_ids` — то
            // есть вложение не прикреплялось бы ни при каких обстоятельствах.
            const response = await fetch("/api/v1/media/upload?purpose=comment", {
              method: "POST",
              body: form,
            });

            if (!response.ok) {
              // Картинку могла отклонить модерация. Причину нужно назвать,
              // иначе непонятно, почему файл просто не прикрепился.
              const problem = (await response.json().catch(() => ({}))) as {
                error?: { message?: string };
              };
              return { ok: false, reason: problem.error?.message ?? labels.uploadFailed };
            }

            const data = (await response.json()) as { attachment_id?: string; size: number };
            if (!data.attachment_id) return { ok: false, reason: labels.uploadFailed };
            return {
              ok: true,
              file: { id: data.attachment_id, name: file.name, size: formatFileSize(data.size, browserLocale()) },
            };
          }),
        );

        // Один проход вместо filter().map().
        const uploaded = results.flatMap((item) => (item.ok ? [item.file] : []));
        const refused = results.find((item) => !item.ok);
        if (refused) setUploadError(refused.reason);
        if (uploaded.length > 0) setAttachments((current) => [...current, ...uploaded]);
      });
    },
    [attachments.length, labels.tooManyFiles, labels.uploadFailed],
  );

  return { attachments, setAttachments, uploadError, setUploadError, isUploading, attach };
}
