"use client";

import { api } from "@/shared/api/browser";
import type {
  CheckoutOut,
  HistoryItem,
  PaymentStatusOut,
  PurchaseOut,
} from "@/features/payments/types";

/**
 * Запросы платёжного API из браузера.
 *
 * Ключ повтора (`Idempotency-Key`) живёт у формы, а не здесь: он принадлежит
 * одной попытке оплаты, и двойной клик по кнопке обязан прийти с тем же
 * ключом, а новая попытка после отказа банка — с новым.
 */

async function checkout(path: string, body: unknown, key: string): Promise<CheckoutOut> {
  const response = await fetch(`/api/v1/payments/${path}`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "Idempotency-Key": key },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const parsed = (await response.json().catch(() => ({}))) as {
      error?: { code?: string; message?: string };
    };
    throw new CheckoutError(response.status, parsed.error?.code ?? "unknown", parsed.error?.message);
  }
  return (await response.json()) as CheckoutOut;
}

/** Отказ при оформлении: код решает, что показать, сообщение — что именно сказать. */
export class CheckoutError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string | undefined,
  ) {
    super(message ?? code);
    this.name = "CheckoutError";
  }
}

export const startDonation = (
  body: { amount_rub: number; email: string | null; comment: string | null },
  key: string,
) => checkout("donations", body, key);

export const startPurchase = (body: { product_id: string; post_slug: string | null }, key: string) =>
  checkout("purchases", body, key);

export const fetchPaymentStatus = (id: string, signal?: AbortSignal) =>
  api<PaymentStatusOut>(`/payments/${id}`, { signal });

export const fetchOwned = (ids: string[], signal?: AbortSignal) =>
  api<{ product_ids: string[] }>(
    `/payments/owned?${ids.map((id) => `ids=${encodeURIComponent(id)}`).join("&")}`,
    { signal },
  );

export const fetchMyPurchases = (signal?: AbortSignal) =>
  api<PurchaseOut[]>("/payments/me/purchases", { signal });

export const fetchMyHistory = (signal?: AbortSignal) =>
  api<HistoryItem[]>("/payments/me/history", { signal });

/** Адрес скачивания из кабинета: сервер ответит переходом на ссылку хранилища. */
export const downloadHref = (purchaseId: string) =>
  `/api/v1/payments/me/purchases/${purchaseId}/download`;

/** Новый ключ повтора на одну попытку оплаты. */
export function newAttemptKey(): string {
  return crypto.randomUUID().replaceAll("-", "");
}
