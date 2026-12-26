"use client";

import { PRODUCT_KIND_LABEL } from "@/features/payments/admin/labels";
import type { ProductAdmin } from "@/features/payments/admin/queries";
import { formatRub, formatSize } from "@/features/payments/lib/money";

const BUTTON =
  "cursor-pointer rounded-[10px] border border-[var(--color-divider)] px-3 py-1.5 text-[13px] font-bold transition-colors hover:bg-[var(--color-surface)] disabled:opacity-50";

type ProductRowProps = {
  product: ProductAdmin;
  isBusy: boolean;
  isConfirming: boolean;
  onEdit: () => void;
  onToggle: () => void;
  onUpload: (file: File) => void;
  onAskDelete: () => void;
  onDelete: () => void;
};

/** Строка товара: что продаётся, где, за сколько, и действия над ним. */
export function ProductRow({
  product,
  isBusy,
  isConfirming,
  onEdit,
  onToggle,
  onUpload,
  onAskDelete,
  onDelete,
}: ProductRowProps) {
  const file = product.file_name
    ? `${product.file_name} · ${formatSize(product.file_size ?? 0, "ru")}`
    : "файл не загружен";
  const inputId = `product-file-${product.id}`;

  return (
    <li className="flex flex-wrap items-center gap-3 p-4">
      <span className="min-w-0 flex-1">
        <span className="block text-[15px] font-bold">{product.title_ru}</span>
        <span className="block text-[13px] tabular-nums opacity-64">
          {PRODUCT_KIND_LABEL[product.kind]} · {formatRub(product.price, "ru")} ₽ · продано{" "}
          {product.sold}
        </span>
        <span className="block font-mono text-[12px] break-all opacity-55">{file}</span>
        <span className="block font-mono text-[12px] opacity-55">
          {product.posts.length > 0
            ? product.posts.map((post) => `/blog/${post.slug}`).join(", ")
            : "ни к одной статье не привязан"}
        </span>
      </span>

      {product.is_active ? (
        <span className="rounded-full bg-[var(--color-accent-2-200)] px-2.5 py-1 text-[12px] font-bold text-[var(--color-accent-2-900)]">
          в продаже
        </span>
      ) : (
        <span className="rounded-full bg-[var(--color-surface)] px-2.5 py-1 text-[12px] font-bold">
          выключен
        </span>
      )}

      <label htmlFor={inputId} className={BUTTON} aria-disabled={isBusy}>
        {product.file_name ? "Заменить файл" : "Загрузить файл"}
        <input
          id={inputId}
          type="file"
          className="sr-only"
          disabled={isBusy}
          onChange={(event) => {
            const chosen = event.target.files?.[0];
            if (chosen) onUpload(chosen);
            event.target.value = "";
          }}
        />
      </label>
      <button type="button" onClick={onToggle} disabled={isBusy || !product.file_name} className={BUTTON}>
        {product.is_active ? "Снять с продажи" : "Включить продажу"}
      </button>
      <button type="button" onClick={onEdit} disabled={isBusy} className={BUTTON}>
        Править
      </button>
      {/* Удаляется только товар без платежей; купленный снимают с продажи. */}
      {isConfirming ? (
        <button type="button" onClick={onDelete} disabled={isBusy} className={`${BUTTON} text-[var(--color-danger)]`}>
          Точно удалить
        </button>
      ) : (
        <button type="button" onClick={onAskDelete} disabled={isBusy} className={BUTTON}>
          Удалить
        </button>
      )}
    </li>
  );
}
