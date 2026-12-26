import "server-only";

import { ApiError, apiFetch } from "@/shared/api/client";
import type { PaymentKind, PaymentStatus, ProductKind } from "@/features/payments/types";

/** Запросы админки платежей: всегда с cookie редакции и без кэша. */
const STAFF = { withUser: true } as const;

export type ProductAdmin = {
  id: string;
  slug: string;
  kind: ProductKind;
  title_ru: string;
  title_en: string | null;
  summary_ru: string;
  summary_en: string | null;
  price: number;
  is_active: boolean;
  file_name: string | null;
  file_size: number | null;
  file_sha256: string | null;
  posts: { id: string; slug: string; title: string }[];
  sold: number;
};

export type PaymentRow = {
  id: string;
  kind: PaymentKind;
  status: PaymentStatus;
  amount: number;
  refunded_amount: number;
  description: string;
  email: string | null;
  provider_payment_id: string | null;
  provider_status: string | null;
  error_code: string | null;
  created_at: string;
  paid_at: string | null;
};

export type PaymentPage = { items: PaymentRow[]; total: number; page: number; pages: number };

export type PaymentEvent = {
  id: string;
  created_at: string;
  source: string;
  provider_status: string | null;
  amount: number | null;
  success: boolean | null;
  error_code: string | null;
  applied: boolean;
  note: string | null;
};

export type PaymentDetail = PaymentRow & {
  comment: string | null;
  product_id: string | null;
  user_id: string | null;
  error_message: string | null;
  expires_at: string | null;
  refunded_at: string | null;
  events: PaymentEvent[];
};

export type PaymentSummary = {
  totals: {
    kind: PaymentKind;
    paid_count: number;
    gross: number;
    refunded: number;
    net: number;
    open_count: number;
    failed_count: number;
  }[];
  months: { month: string; kind: PaymentKind; paid_count: number; net: number }[];
};

export const fetchAdminProducts = () => apiFetch<ProductAdmin[]>("/admin/shop/products", STAFF);

/**
 * Деньги видит только администратор. Автор, открывший раздел, получает 403
 * — и страница говорит об этом, а не падает.
 */
export async function fetchPaymentsOrNull<T>(path: string): Promise<T | null> {
  try {
    return await apiFetch<T>(path, STAFF);
  } catch (error) {
    if (error instanceof ApiError && (error.status === 403 || error.status === 404)) return null;
    throw error;
  }
}

export function paymentsPath(kind?: string, status?: string, page?: number): string {
  const query = new URLSearchParams();
  if (kind) query.set("kind", kind);
  if (status) query.set("status", status);
  if (page && page > 1) query.set("page", String(page));
  const suffix = query.toString();
  return `/admin/shop/payments${suffix ? `?${suffix}` : ""}`;
}
