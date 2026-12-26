"use client";

import { useCallback, useRef, useState } from "react";

import { deleteAvatar, uploadAvatar } from "@/features/account/api/client";
import { errorMessage } from "@/shared/api/browser";
import type { User } from "@/shared/api/account-types";
import { Avatar } from "@/shared/ui/Avatar";
import { useToast } from "@/shared/ui/Toaster";

/** Сторона готового кадра. Аватар нигде не показывается крупнее 84px, но в
 *  ретине это 168, а на странице автора — 120: 512 покрывает всё с запасом. */
const SIDE = 512;
/** Качество JPEG-подобного сжатия WebP: выше не отличить глазом, ниже видно. */
const QUALITY = 0.9;
/** Что принимает форма. Сервер проверяет то же самое ещё раз — и по сигнатуре
 *  файла, а не по расширению: атрибут `accept` останавливает опечатку, а не
 *  того, кто подменяет тип нарочно. */
const ACCEPT = "image/png,image/jpeg,image/webp";
/** Потолок на входе: не то, что уйдёт на сервер, а то, что браузер согласится
 *  открыть. Снимок с телефона — это 5–12 МБ, и отвергать их нельзя: мы их
 *  уменьшаем. Но и читать в память гигабайт незачем. */
const MAX_INPUT_BYTES = 30 * 1024 * 1024;

type Labels = {
  change: string;
  remove: string;
  hint: string;
  tooBig: string;
  badType: string;
  failed: string;
  saved: string;
  removed: string;
};

/**
 * Аватар: загрузка, обрезка и удаление.
 *
 * Прежде кнопка «Сменить аватар» не делала ничего — ни обработчика, ни
 * загрузчика за ней не было, а поле `avatar_url` в профиле оставалось пустым
 * у всех.
 *
 * Обрезка и сжатие делаются здесь, в браузере, а не на сервере. Причины две.
 * Первая — сервер не должен разбирать чужие изображения: библиотека
 * декодирования картинок это самая большая поверхность атаки, какую можно
 * добавить в API одним импортом. Вторая — читателю с телефона незачем
 * отправлять двенадцать мегабайт ради кружка в 84 пикселя.
 *
 * Кадр берётся по центру и квадратный: аватар везде показывается кругом, и
 * прямоугольная картинка в нём обрезается всё равно — лучше это сделать
 * предсказуемо и один раз.
 */
export function AvatarEditor({
  user,
  labels,
  onChange,
}: {
  user: User;
  labels: Labels;
  onChange: (next: User) => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isBusy, setBusy] = useState(false);
  const notify = useToast();

  const pick = useCallback(
    async (file: File | undefined) => {
      if (!file) return;
      if (!ACCEPT.split(",").includes(file.type)) {
        notify(labels.badType, "error");
        return;
      }
      if (file.size > MAX_INPUT_BYTES) {
        notify(labels.tooBig, "error");
        return;
      }

      setBusy(true);
      try {
        const square = await cropToSquare(file);
        const next = await uploadAvatar(square, "avatar.webp");
        onChange(next);
        notify(labels.saved);
      } catch (error) {
        notify(errorMessage(error, labels.failed), "error");
      } finally {
        setBusy(false);
        // Тот же файл, выбранный повторно, не вызывает change без сброса.
        if (inputRef.current) inputRef.current.value = "";
      }
    },
    [labels, notify, onChange],
  );

  const remove = useCallback(async () => {
    setBusy(true);
    try {
      onChange(await deleteAvatar());
      notify(labels.removed);
    } catch (error) {
      notify(errorMessage(error, labels.failed), "error");
    } finally {
      setBusy(false);
    }
  }, [labels, notify, onChange]);

  return (
    <div className="flex items-center gap-5">
      <Avatar
        name={user.display_name}
        src={user.avatar_url}
        size={84}
        tone="bg-[var(--color-accent-2-200)] text-[var(--color-accent-2-800)]"
      />
      <div>
        <p className="font-[family-name:var(--font-heading)] text-[24px] tracking-[-0.02em]">
          {user.display_name}
        </p>
        <p className="text-[14px] opacity-70">{user.email}</p>
        <div className="mt-2.5 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            disabled={isBusy}
            aria-busy={isBusy}
            className="lift inline-flex rounded-full border border-[var(--color-divider)] px-3.5 py-[7px] text-[13px] font-bold hover:bg-[var(--color-bg)] disabled:opacity-60"
          >
            {labels.change}
          </button>
          {user.avatar_url ? (
            <button
              type="button"
              onClick={remove}
              disabled={isBusy}
              className="lift inline-flex rounded-full px-3 py-[7px] text-[13px] font-bold text-[var(--color-danger)] hover:bg-[var(--color-bg)] disabled:opacity-60"
            >
              {labels.remove}
            </button>
          ) : null}
        </div>
        <p className="mt-1.5 text-[12px] opacity-60">{labels.hint}</p>
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPT}
          className="sr-only"
          aria-label={labels.change}
          onChange={(event) => void pick(event.target.files?.[0])}
        />
      </div>
    </div>
  );
}

/**
 * Обрезает картинку в квадрат по центру и уменьшает до стороны аватара.
 *
 * `createImageBitmap` вместо `<img>`: он декодирует вне главного потока, и
 * снимок с телефона не подвешивает интерфейс на время разбора. Ресурс
 * освобождается явно — на слабом телефоне десяток нерелизнутых битмапов
 * заметен.
 */
async function cropToSquare(file: File): Promise<Blob> {
  const bitmap = await createImageBitmap(file);
  try {
    const side = Math.min(bitmap.width, bitmap.height);
    const canvas = document.createElement("canvas");
    canvas.width = SIDE;
    canvas.height = SIDE;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("canvas unavailable");
    context.drawImage(
      bitmap,
      (bitmap.width - side) / 2,
      (bitmap.height - side) / 2,
      side,
      side,
      0,
      0,
      SIDE,
      SIDE,
    );
    return await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob(
        (blob) => (blob ? resolve(blob) : reject(new Error("encode failed"))),
        "image/webp",
        QUALITY,
      );
    });
  } finally {
    bitmap.close();
  }
}
