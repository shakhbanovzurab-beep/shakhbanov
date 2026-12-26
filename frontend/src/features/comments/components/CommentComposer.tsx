"use client";

import { useCallback, useRef } from "react";

import { Avatar } from "@/shared/ui/Avatar";
import { Toast, type ToastTone } from "@/shared/ui/Toast";

import { useAttachments } from "../useAttachments";
import { useCommentSubmit } from "../useCommentSubmit";
import { useEditorCommands } from "../useEditorCommands";

import { toMarkdown } from "../lib/markdown";

import { CommentCounter } from "./CommentCounter";
import type { FormatLabels } from "./format-labels";
import { FormatPill } from "./FormatPill";
import { RichField } from "./RichField";

export type ComposerLabels = FormatLabels & {
  /** Строка о согласии на публикацию (ст. 10.1 152-ФЗ) с местом {consent}. */
  writeComment: string;
  send: string;
  sent: string;
  published: string;
  sendFailed: string;
  tooLong: string;
  charsLeft: string;
  attach: string;
  uploadFailed: string;
  tooManyFiles: string;
  removeFile: string;
  toastClose: string;
};

type CommentComposerProps = {
  postId: string;
  /** Имя и аватарка вошедшего — для плашки слева от поля. */
  viewer: { name: string; avatarUrl: string | null };
  /** Комментарий, на который отвечают; null — новая ветка. */
  parentId?: string | null;
  /** Подпись поля: у ответа она своя. */
  placeholder?: string;
  /** Вызывается после успешной публикации — обновить дерево обсуждения. */
  onPosted: () => void;
  labels: ComposerLabels;
};

/**
 * Редактор комментария — один на весь сайт.
 *
 * Под статьёй и на странице обсуждения раньше стояли две разные формы: одна с
 * постоянным тулбаром, другая однострочная. Расхождение было видно глазом и
 * рано или поздно расходилось бы и поведением, поэтому форма осталась одна.
 *
 * Из постоянных элементов у неё только скрепка: вложение прикладывают до того,
 * как написан текст, и прятать её некуда. Разметка и формулы переехали в
 * пилюлю, которая всплывает над выделенным фрагментом, — она нужна, когда
 * правят уже написанное, а не всё время.
 */
export function CommentComposer({
  postId,
  viewer,
  parentId = null,
  placeholder,
  onPosted,
  labels,
}: CommentComposerProps) {
  const { submit, toast, dismiss, isPending } = useCommentSubmit(postId, labels);
  const { attachments, setAttachments, uploadError, setUploadError, isUploading, attach } =
    useAttachments(labels);
  const fieldRef = useRef<HTMLDivElement>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const { command, revision, touch } = useEditorCommands(fieldRef);

  const send = () => {
    const field = fieldRef.current;
    if (!field) return;

    submit(
      {
        body: toMarkdown(field),
        parentId,
        attachmentIds: attachments.map((file) => file.id),
      },
      () => {
        field.innerHTML = "";
        setAttachments([]);
        touch();
        onPosted();
      },
    );
  };

  const dismissToast = useCallback(() => {
    setUploadError(null);
    dismiss();
  }, [dismiss, setUploadError]);

  // Уведомление живёт в углу экрана, а не в форме: длинная причина отказа
  // раздвигала бы карточку и уводила кнопку из-под курсора.
  const notice = uploadError !== null ? { text: uploadError, tone: "error" as ToastTone } : toast;

  return (
    <>
      <Toast
        message={notice?.text ?? null}
        tone={notice?.tone ?? "success"}
        onDismiss={dismissToast}
        closeLabel={labels.toastClose}
      />
      <FormatPill fieldRef={fieldRef} onCommand={command} labels={labels} />

      <form
        ref={formRef}
        action={send}
        className="rounded-[24px] border border-[var(--color-divider)] px-4 py-3"
      >
        {/* На телефоне кнопки уходят вторым рядом вправо: в одном ряду с
            аватаром и скрепкой полю оставалось ~140px, и подсказка «Написать
            комментарий…» ломалась на три строки. */}
        <div className="flex gap-3 @max-[520px]/app:flex-wrap @max-[520px]/app:gap-y-2">
          {/* Аватар прижат к низу: на объёмном комментарии он должен стоять
              у последней строки, а не висеть посреди текста. */}
          <div className="flex flex-none items-end self-stretch pb-1">
            <Avatar
              name={viewer.name}
              src={viewer.avatarUrl}
              size={36}
              tone="bg-[var(--color-accent-2-300)] text-[var(--color-accent-2-900)]"
            />
          </div>
          <RichField
            fieldRef={fieldRef}
            placeholder={placeholder ?? labels.writeComment}
            onInput={touch}
          />

          {/* Действия прижаты к низу: на объёмном комментарии они должны
              стоять у последней строки, вровень с аватаром. Счётчик идёт
              первым в том же ряду — остаток относится к тому, что набрано,
              и читается по пути к кнопке. */}
          <div className="flex flex-none items-end self-stretch @max-[520px]/app:basis-full @max-[520px]/app:justify-end">
            <div className="flex items-center gap-1">
              <CommentCounter fieldRef={fieldRef} revision={revision} label={labels.charsLeft} />

              <label
                title={labels.attach}
                className="grid size-9 cursor-pointer place-items-center rounded-full opacity-70 transition-colors hover:bg-[var(--color-surface)] hover:opacity-100"
              >
                <svg
                  aria-hidden
                  width="17"
                  height="17"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M20 11.5l-7.6 7.6a4.5 4.5 0 0 1-6.4-6.4l8-8a3 3 0 0 1 4.3 4.3l-8 8a1.6 1.6 0 0 1-2.2-2.2l7.3-7.3" />
                </svg>
                <span className="sr-only">{labels.attach}</span>
                <input
                  type="file"
                  multiple
                  className="hidden"
                  onChange={(event) => {
                    if (event.target.files?.length) attach(event.target.files);
                    event.target.value = "";
                  }}
                />
              </label>

              <button
                type="submit"
                disabled={isPending || isUploading}
                className="lift rounded-full bg-[var(--color-accent)] px-5 py-[9px] text-[14px] font-bold text-[var(--color-on-accent)] disabled:opacity-50"
              >
                {labels.send}
              </button>
            </div>
          </div>
        </div>

        {attachments.length > 0 ? (
          <ul className="mt-2.5 flex flex-wrap gap-2 pl-[48px]">
            {attachments.map((file) => (
              <li
                key={file.id}
                className="flex items-center gap-[9px] rounded-full bg-[var(--color-surface)] px-3 py-[7px] text-[12.5px]"
              >
                <span aria-hidden className="opacity-64">
                  ⌗
                </span>
                <span className="max-w-[180px] truncate">{file.name}</span>
                <span className="opacity-55">{file.size}</span>
                <button
                  type="button"
                  onClick={() =>
                    setAttachments((current) => current.filter((item) => item.id !== file.id))
                  }
                  aria-label={`${labels.removeFile} ${file.name}`}
                  className="text-[14px] opacity-55 transition-opacity hover:opacity-100"
                >
                  <span aria-hidden>✕</span>
                </button>
              </li>
            ))}
          </ul>
        ) : null}
      </form>
    </>
  );
}
