"use client";

import Image from "next/image";

import type { Draft } from "@/features/admin/lib/project-draft";
import { FIELD, LABEL } from "@/features/admin/lib/project-fields";

/** Сторона предпросмотра логотипа: тот же квадрат, что и в карточке, но мельче. */
const PREVIEW_SIZE = 44;

/** Логотип проекта: загрузка файла с превью или адрес из статики сайта. */
export function ProjectLogoField({
  draft,
  isUploading,
  onChange,
  onUpload,
}: {
  draft: Draft;
  isUploading: boolean;
  onChange: <K extends keyof Draft>(key: K, value: Draft[K]) => void;
  onUpload: (file: File) => void;
}) {
  return (
    <div>
      <label htmlFor="project-logo" className={LABEL}>
        Логотип — квадратная картинка, PNG или WebP
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <input
          id="project-logo"
          type="file"
          accept="image/*"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) onUpload(file);
          }}
          className="text-[13px]"
        />
        {isUploading ? <span className="text-[13px] opacity-70">Загружаю…</span> : null}
        {draft.logo_url ? (
          <Image
            src={draft.logo_url}
            alt="Загруженный логотип"
            width={PREVIEW_SIZE}
            height={PREVIEW_SIZE}
            sizes={`${PREVIEW_SIZE}px`}
            className="size-11 rounded-[10px] object-contain"
          />
        ) : null}
      </div>
      {/* Адрес виден и правится руками: логотип можно не загружать, а взять
          из статики сайта — так стоит знак первого проекта. Сервер всё
          равно примет только свои адреса. */}
      <input
        aria-label="Адрес логотипа"
        value={draft.logo_url}
        onChange={(event) => onChange("logo_url", event.target.value)}
        required
        placeholder="/projects/whisperer.webp"
        className={`${FIELD} mt-2 font-mono text-[12px]`}
      />
    </div>
  );
}
