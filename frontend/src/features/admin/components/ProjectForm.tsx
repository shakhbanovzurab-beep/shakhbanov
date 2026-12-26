"use client";

import { ProjectLogoField } from "@/features/admin/components/ProjectLogoField";
import type { Draft } from "@/features/admin/lib/project-draft";
import { FIELD, LABEL } from "@/features/admin/lib/project-fields";

type ProjectFormProps = {
  draft: Draft;
  /** Заводится новый проект или правится существующий — от этого заголовок. */
  isNew: boolean;
  isSaving: boolean;
  isUploading: boolean;
  onChange: <K extends keyof Draft>(key: K, value: Draft[K]) => void;
  onUpload: (file: File) => void;
  onSubmit: () => void;
  onCancel: () => void;
};

/**
 * Форма проекта: та же для создания и для правки.
 *
 * Двух форм здесь быть не может — поля у создания и правки одни и те же, и
 * разъехались бы они на первой же добавленной строке. Отличается только
 * заголовок, и это довод формы, а не повод для второго компонента.
 */
export function ProjectForm({
  draft,
  isNew,
  isSaving,
  isUploading,
  onChange,
  onUpload,
  onSubmit,
  onCancel,
}: ProjectFormProps) {
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
      className="space-y-4 rounded-2xl border border-[var(--color-divider)] p-5"
    >
      <h2 className="text-[16px] font-bold">{isNew ? "Новый проект" : "Правка проекта"}</h2>

      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <label htmlFor="project-name" className={LABEL}>
            Название
          </label>
          <input
            id="project-name"
            value={draft.name}
            onChange={(event) => onChange("name", event.target.value)}
            required
            maxLength={120}
            className={FIELD}
          />
        </div>

        <div>
          <label htmlFor="project-slug" className={LABEL}>
            Слаг — латиница, цифры и дефис
          </label>
          <input
            id="project-slug"
            value={draft.slug}
            onChange={(event) => onChange("slug", event.target.value)}
            required
            pattern="[a-z0-9\-]+"
            maxLength={140}
            className={FIELD}
          />
        </div>

        <div>
          <label htmlFor="project-href" className={LABEL}>
            Адрес сайта
          </label>
          <input
            id="project-href"
            type="url"
            value={draft.href}
            onChange={(event) => onChange("href", event.target.value)}
            required
            placeholder="https://example.com/"
            className={FIELD}
          />
        </div>

        <div>
          <label htmlFor="project-year" className={LABEL}>
            Год начала
          </label>
          <input
            id="project-year"
            type="number"
            min={1990}
            max={2100}
            value={draft.since_year}
            onChange={(event) => onChange("since_year", event.target.value)}
            required
            className={FIELD}
          />
        </div>
      </div>

      <div>
        <label htmlFor="project-summary-ru" className={LABEL}>
          Описание по-русски — два-три предложения
        </label>
        <textarea
          id="project-summary-ru"
          value={draft.summary_ru}
          onChange={(event) => onChange("summary_ru", event.target.value)}
          required
          maxLength={600}
          rows={3}
          className={FIELD}
        />
      </div>

      <div>
        <label htmlFor="project-summary-en" className={LABEL}>
          Описание по-английски
        </label>
        <textarea
          id="project-summary-en"
          value={draft.summary_en}
          onChange={(event) => onChange("summary_en", event.target.value)}
          required
          maxLength={600}
          rows={3}
          className={FIELD}
        />
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <label htmlFor="project-stack" className={LABEL}>
            Стек — метки через запятую, не больше восьми
          </label>
          <input
            id="project-stack"
            value={draft.stack}
            onChange={(event) => onChange("stack", event.target.value)}
            placeholder="LLM, Speech-to-Text, RAG"
            className={FIELD}
          />
        </div>

        <div>
          <label htmlFor="project-position" className={LABEL}>
            Позиция — меньше значит выше
          </label>
          <input
            id="project-position"
            type="number"
            value={draft.position}
            onChange={(event) => onChange("position", event.target.value)}
            required
            className={FIELD}
          />
        </div>
      </div>

      <ProjectLogoField draft={draft} isUploading={isUploading} onChange={onChange} onUpload={onUpload} />

      <label className="flex items-center gap-2.5 text-[14px]">
        <input
          type="checkbox"
          checked={draft.is_published}
          onChange={(event) => onChange("is_published", event.target.checked)}
        />
        Показывать на сайте
      </label>

      <div className="flex gap-2">
        <button
          type="submit"
          disabled={isSaving || isUploading}
          className="rounded-[10px] bg-[var(--color-text)] px-4 py-2 text-[13px] font-bold text-[var(--color-bg)] disabled:opacity-50"
        >
          Сохранить
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-[10px] border border-[var(--color-divider)] px-3 py-1.5 text-[13px] font-bold transition-colors hover:bg-[var(--color-surface)]"
        >
          Отмена
        </button>
      </div>
    </form>
  );
}
