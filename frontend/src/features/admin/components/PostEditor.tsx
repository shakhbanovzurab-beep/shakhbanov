"use client";

import { useMemo, useState, useTransition } from "react";

import { PreviewLine } from "@/features/admin/components/PreviewLine";
import { parsePreview } from "@/features/admin/lib/markdown-preview";
import type { CategoryRead } from "@/shared/api/types";

/** Подсказки Leo в правой колонке — список из прототипа. */
const LEO_ACTIONS = [
  { key: "lead", label: "Черновик анонса" },
  { key: "seo", label: "SEO-описание" },
  { key: "translate", label: "Перевести на английский" },
  { key: "tags", label: "Подобрать теги" },
] as const;

/**
 * Редактор статьи: markdown, живое превью и панель метаданных.
 *
 * Три колонки складываются друг под друга на узких экранах — это делает
 * класс ed-grid в globals.css.
 */
export function PostEditor({
  categories,
  initialMarkdown,
}: {
  categories: CategoryRead[];
  initialMarkdown: string;
}) {
  const [markdown, setMarkdown] = useState(initialMarkdown);
  const [leoText, setLeoText] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();

  const preview = useMemo(() => parsePreview(markdown), [markdown]);
  const wordCount = useMemo(
    () => markdown.split(/\s+/).filter(Boolean).length,
    [markdown],
  );

  const askLeo = (key: string) => {
    startTransition(async () => {
      const response = await fetch("/api/v1/leo/assist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: key, markdown }),
      });
      const data = response.ok ? ((await response.json()) as { text?: string }) : null;
      setLeoText(data?.text ?? "Leo сейчас недоступен — попробуйте позже.");
    });
  };

  const save = (status: "published" | "draft") => (formData: FormData) => {
    startTransition(async () => {
      const response = await fetch("/api/v1/admin/posts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          body_md: markdown,
          slug: formData.get("slug"),
          category_slug: formData.get("category"),
          status,
        }),
      });
      setNotice(response.ok ? "Сохранено" : "Не удалось сохранить");
    });
  };

  return (
    <div className="ed-grid grid items-start gap-4 xl:grid-cols-[minmax(340px,1fr)_minmax(340px,1fr)_280px]">
      <section className="ed-pane flex min-h-[640px] flex-col overflow-hidden rounded-[20px] border border-[var(--color-divider)]">
        <div className="flex items-center gap-2 border-b border-[var(--color-divider)] bg-[var(--color-surface)] px-3.5 py-2.5">
          <span className="flex-1 text-[12px] tracking-[0.1em] uppercase opacity-70">Markdown</span>
          <span className="font-mono text-[12px] opacity-60">{wordCount} слов</span>
        </div>
        <textarea
          value={markdown}
          onChange={(event) => setMarkdown(event.target.value)}
          aria-label="Markdown статьи"
          className="flex-1 resize-none border-0 bg-transparent p-[18px] font-mono text-[14px] leading-[1.7] outline-none"
        />
      </section>

      <section className="ed-pane flex min-h-[640px] flex-col overflow-hidden rounded-[20px] border border-[var(--color-divider)]">
        <div className="border-b border-[var(--color-divider)] bg-[var(--color-surface)] px-3.5 py-2.5 text-[12px] tracking-[0.1em] uppercase opacity-70">
          Превью
        </div>
        <div className="overflow-auto p-[22px]">
          {preview.map((block) => (
            <PreviewLine key={block.id} block={block} />
          ))}
        </div>
      </section>

      <form action={save("published")} className="flex flex-col gap-3">
        <fieldset className="flex flex-col gap-3 rounded-[18px] border border-[var(--color-divider)] p-[18px]">
          <legend className="text-[14px] font-bold">Публикация</legend>
          <label className="block">
            <span className="mb-1.5 block text-[12px] opacity-70">Раздел</span>
            <select
              name="category"
              className="w-full rounded-[10px] border border-[var(--color-divider)] bg-[var(--color-bg)] px-3 py-2.5 text-[14px]"
            >
              {categories.map((category) => (
                <option key={category.slug} value={category.slug}>
                  {category.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="mb-1.5 block text-[12px] opacity-70">Slug</span>
            <input
              name="slug"
              defaultValue="stl-decomposition"
              className="w-full rounded-[10px] border border-[var(--color-divider)] bg-[var(--color-bg)] px-3 py-2.5 font-mono text-[12.5px] outline-none"
            />
          </label>
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={isPending}
              className="flex-1 rounded-full bg-[var(--color-accent)] py-2.5 text-center text-[14px] font-bold text-[var(--color-on-accent)] disabled:opacity-60"
            >
              Опубликовать
            </button>
            <button
              type="submit"
              formAction={save("draft")}
              disabled={isPending}
              className="rounded-full border border-[var(--color-divider)] px-4 py-2.5 text-[14px] font-bold disabled:opacity-60"
            >
              Черновик
            </button>
          </div>
          <p aria-live="polite" className="text-[13px] opacity-70">
            {notice}
          </p>
        </fieldset>

        <div className="flex flex-col gap-2.5 rounded-[18px] border border-[var(--color-divider)] p-[18px]">
          <div className="flex items-center gap-[9px]">
            <span
              aria-hidden
              className="grid size-[22px] place-items-center rounded-[7px] bg-[var(--color-accent)]"
            >
              <span className="flex gap-[3px]">
                <span className="block h-[7px] w-0.5 rounded-full bg-white" />
                <span className="block h-[7px] w-0.5 rounded-full bg-white" />
              </span>
            </span>
            <span className="flex-1 text-[14px] font-bold">Leo помогает</span>
          </div>
          {LEO_ACTIONS.map((action) => (
            <button
              key={action.key}
              type="button"
              onClick={() => askLeo(action.key)}
              className="row-h flex items-center gap-2.5 rounded-[12px] border border-[var(--color-divider)] px-[11px] py-[9px] text-left text-[12.5px]"
            >
              <span className="flex-1">{action.label}</span>
              <span aria-hidden className="opacity-50">
                ↗
              </span>
            </button>
          ))}
          {leoText ? (
            <p className="rounded-[12px] bg-[var(--color-surface)] p-3 text-[12.5px] leading-[1.55]">
              {leoText}
            </p>
          ) : null}
        </div>

        <div className="rounded-[18px] border border-[var(--color-divider)] p-[18px]">
          <p className="mb-2.5 text-[14px] font-bold">SEO</p>
          <p className="text-[13px] leading-[1.5] opacity-70">
            Заголовок и описание собираются при сохранении.
            <br />
            hreflang: ru, en
          </p>
        </div>
      </form>
    </div>
  );
}
