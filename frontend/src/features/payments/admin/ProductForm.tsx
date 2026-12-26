"use client";

import { FIELD, LABEL } from "@/features/admin/lib/project-fields";
import { PRODUCT_KIND_LABEL } from "@/features/payments/admin/labels";
import type { ProductDraft } from "@/features/payments/admin/product-draft";
import type { ProductKind } from "@/features/payments/types";

const BUTTON =
  "rounded-[10px] border border-[var(--color-divider)] px-3 py-1.5 text-[13px] font-bold transition-colors hover:bg-[var(--color-surface)] disabled:opacity-50";

type ProductFormProps = {
  draft: ProductDraft;
  isNew: boolean;
  isSaving: boolean;
  onChange: <K extends keyof ProductDraft>(key: K, value: ProductDraft[K]) => void;
  onSubmit: () => void;
  onCancel: () => void;
};

/** Поле формы: подпись и ввод, связанные `htmlFor`. */
function Field({
  id,
  label,
  children,
}: {
  id: string;
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <label htmlFor={id} className={LABEL}>
        {label}
      </label>
      {children}
    </div>
  );
}

/**
 * Форма товара. Файл и включение продажи — вне формы, в строке списка:
 * продажа включается только у товара с загруженным файлом.
 */
export function ProductForm({ draft, isNew, isSaving, onChange, onSubmit, onCancel }: ProductFormProps) {
  const text = (key: keyof ProductDraft) => (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    onChange(key, event.target.value);

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
      className="grid gap-4 rounded-2xl border border-[var(--color-divider)] p-5 md:grid-cols-2"
    >
      <Field id="product-title-ru" label="Название (рус.)">
        <input id="product-title-ru" required maxLength={200} value={draft.title_ru} onChange={text("title_ru")} className={FIELD} />
      </Field>
      <Field id="product-title-en" label="Название (англ., необязательно)">
        <input id="product-title-en" maxLength={200} value={draft.title_en} onChange={text("title_en")} className={FIELD} />
      </Field>
      <Field id="product-slug" label="Адрес (латиница, через дефис)">
        <input
          id="product-slug"
          required
          pattern="[a-z0-9]+(-[a-z0-9]+)*"
          spellCheck={false}
          value={draft.slug}
          onChange={text("slug")}
          className={`${FIELD} font-mono`}
        />
      </Field>
      <Field id="product-price" label="Цена, ₽ (например, 490 или 490,50)">
        <input
          id="product-price"
          required
          inputMode="decimal"
          value={draft.price}
          onChange={text("price")}
          className={`${FIELD} tabular-nums`}
        />
      </Field>
      <Field id="product-kind" label="Вид материала">
        <select
          id="product-kind"
          value={draft.kind}
          onChange={(event) => onChange("kind", event.target.value as ProductKind)}
          className={FIELD}
        >
          {Object.entries(PRODUCT_KIND_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      <Field id="product-posts" label="Статьи: адреса через запятую, например lineynaya-regressiya">
        <input
          id="product-posts"
          spellCheck={false}
          value={draft.posts}
          onChange={text("posts")}
          className={`${FIELD} font-mono`}
        />
      </Field>
      <Field id="product-summary-ru" label="Описание (рус.)">
        <textarea id="product-summary-ru" required rows={4} maxLength={2000} value={draft.summary_ru} onChange={text("summary_ru")} className={FIELD} />
      </Field>
      <Field id="product-summary-en" label="Описание (англ.) — без него товар не показан в английской статье">
        <textarea id="product-summary-en" rows={4} maxLength={2000} value={draft.summary_en} onChange={text("summary_en")} className={FIELD} />
      </Field>
      <div className="flex gap-2 md:col-span-2">
        <button type="submit" disabled={isSaving} className={BUTTON}>
          {isNew ? "Создать товар" : "Сохранить"}
        </button>
        <button type="button" onClick={onCancel} disabled={isSaving} className={BUTTON}>
          Отмена
        </button>
      </div>
    </form>
  );
}
