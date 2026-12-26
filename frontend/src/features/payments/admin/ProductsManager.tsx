"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { explainFailure } from "@/features/admin/lib/project-draft";
import { ProductForm } from "@/features/payments/admin/ProductForm";
import { ProductRow } from "@/features/payments/admin/ProductRow";
import type { ProductAdmin } from "@/features/payments/admin/queries";
import {
  blankProduct,
  draftOfProduct,
  kopecksOf,
  postSlugs,
  productPayload,
  type ProductDraft,
} from "@/features/payments/admin/product-draft";

const API = "/api/v1/admin/shop";
const BUTTON =
  "rounded-[10px] border border-[var(--color-divider)] px-3 py-1.5 text-[13px] font-bold transition-colors hover:bg-[var(--color-surface)] disabled:opacity-50";

async function call(method: string, path: string, body?: unknown | FormData): Promise<Response> {
  const isForm = body instanceof FormData;
  return fetch(`${API}${path}`, {
    method,
    headers: body === undefined || isForm ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
  });
}

/**
 * Витрина цифровых материалов: товары, их файлы и статьи.
 *
 * Товар заводится выключенным. Продажа включается в строке списка и только
 * у товара с файлом — иначе кнопка «Купить» продала бы пустоту, и сервер
 * такое включение отклоняет.
 */
export function ProductsManager({ products }: { products: ProductAdmin[] }) {
  const router = useRouter();
  // `null` — форма закрыта, `""` — новый товар, иначе правится товар с этим id.
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState<ProductDraft>(blankProduct);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();

  const set = <K extends keyof ProductDraft>(key: K, value: ProductDraft[K]) =>
    setDraft((current) => ({ ...current, [key]: value }));

  const run = (steps: () => Promise<Response | null>) => {
    setError(null);
    startTransition(async () => {
      const failed = await steps();
      if (failed && !failed.ok) {
        setError(await explainFailure(failed));
        return;
      }
      setEditing(null);
      setConfirming(null);
      router.refresh();
    });
  };

  const save = () => {
    const price = kopecksOf(draft.price);
    if (price === null) {
      setError("Цена — число рублей, например 490 или 490,50");
      return;
    }
    run(async () => {
      const payload = productPayload(draft, price);
      const saved = editing ? await call("PATCH", `/products/${editing}`, payload) : await call("POST", "/products", payload);
      if (!saved.ok) return saved;
      const { id } = (await saved.json()) as ProductAdmin;
      const linked = await call("PUT", `/products/${id}/posts`, { post_slugs: postSlugs(draft.posts) });
      return linked.ok ? null : linked;
    });
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <p className="flex-1 text-[14px] opacity-70">
          Цифровые материалы в конце статей. Цена меняется только для новых покупок.
        </p>
        <button
          type="button"
          onClick={() => {
            setDraft(blankProduct());
            setEditing("");
          }}
          className={BUTTON}
          disabled={isPending}
        >
          Добавить товар
        </button>
      </div>

      {error ? (
        <p role="alert" className="rounded-[12px] bg-[var(--color-surface)] p-3 text-[14px]">
          {error}
        </p>
      ) : null}

      {editing === null ? null : (
        <ProductForm
          draft={draft}
          isNew={editing === ""}
          isSaving={isPending}
          onChange={set}
          onSubmit={save}
          onCancel={() => setEditing(null)}
        />
      )}

      {products.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-[var(--color-divider)] p-8 text-center opacity-70">
          Товаров пока нет.
        </p>
      ) : (
        <ul className="divide-y divide-[var(--color-divider)] rounded-2xl border border-[var(--color-divider)]">
          {products.map((product) => (
            <ProductRow
              key={product.id}
              product={product}
              isBusy={isPending}
              isConfirming={confirming === product.id}
              onEdit={() => {
                setDraft(draftOfProduct(product));
                setEditing(product.id);
              }}
              onToggle={() => run(() => call("PATCH", `/products/${product.id}`, { is_active: !product.is_active }))}
              onUpload={(file) => {
                const form = new FormData();
                form.append("file", file);
                run(() => call("POST", `/uploads/${product.id}`, form));
              }}
              onAskDelete={() => setConfirming(product.id)}
              onDelete={() => run(() => call("DELETE", `/products/${product.id}`))}
            />
          ))}
        </ul>
      )}
    </div>
  );
}
