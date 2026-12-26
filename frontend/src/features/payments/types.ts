/**
 * Ответы платёжного API. Суммы — целые копейки, как в книге и у банка:
 * перевод в рубли — только при показе (`lib/money.ts`).
 */

export type PaymentKind = "donation" | "purchase";

export type PaymentStatus =
  | "created"
  | "pending"
  | "authorized"
  | "paid"
  | "partially_refunded"
  | "refunded"
  | "rejected"
  | "canceled"
  | "failed";

export type ProductKind = "source_code" | "script" | "archive" | "template" | "dataset" | "other";

export type PaymentsConfig = {
  enabled: boolean;
  demo: boolean;
  donation_min_rub: number;
  donation_max_rub: number;
  presets_rub: number[];
  email_required: boolean;
};

export type CheckoutOut = {
  payment_id: string;
  status: PaymentStatus;
  payment_url: string | null;
};

export type ProductCard = {
  id: string;
  slug: string;
  kind: ProductKind;
  title: string;
  summary: string;
  price: number;
  file_name: string | null;
  file_size: number | null;
};

export type PaymentStatusOut = {
  id: string;
  kind: PaymentKind;
  status: PaymentStatus;
  amount: number;
  created_at: string;
  product: { id: string; slug: string; title: string } | null;
  purchase_id: string | null;
};

export type PurchaseOut = {
  id: string;
  product: ProductCard;
  amount: number;
  paid_at: string | null;
  revoked: boolean;
  download_count: number;
};

export type HistoryItem = {
  id: string;
  kind: PaymentKind;
  status: PaymentStatus;
  amount: number;
  refunded_amount: number;
  description: string;
  created_at: string;
  paid_at: string | null;
};

/** Итоговые состояния: дальше платёж не изменится без возврата. */
export const SETTLED: ReadonlySet<PaymentStatus> = new Set([
  "paid",
  "partially_refunded",
  "refunded",
  "rejected",
  "canceled",
  "failed",
]);
