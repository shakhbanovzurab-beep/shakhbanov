import "server-only";

import { apiFetch } from "@/shared/api/client";
import type { Locale } from "@/shared/api/types";
import type { PaymentsConfig, ProductCard } from "@/features/payments/types";

/**
 * Товары статьи меняются редко, а страница статьи кэшируется: пять минут и
 * тег `products`, который админка сбрасывает после каждой правки товара.
 * Признак «уже куплено» здесь не запрашивается — он персональный и
 * догружается в браузере, иначе страница статьи перестала бы кэшироваться.
 */
const PRODUCTS_REVALIDATE = 300;

/** Товары в конце статьи. Сбой API — пустой список, а не сломанная статья. */
export async function fetchPostProducts(postId: string, locale: Locale): Promise<ProductCard[]> {
  try {
    return await apiFetch<ProductCard[]>(`/payments/posts/${postId}/products?locale=${locale}`, {
      revalidate: PRODUCTS_REVALIDATE,
      tags: ["products"],
    });
  } catch {
    return [];
  }
}

/** Настройки формы пожертвования: включены ли платежи, пределы, подсказки. */
export async function fetchPaymentsConfig(): Promise<PaymentsConfig | null> {
  try {
    return await apiFetch<PaymentsConfig>("/payments/config", { revalidate: 60, tags: ["payments"] });
  } catch {
    return null;
  }
}
