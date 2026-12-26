import type { PaymentKind, PaymentStatus, ProductKind } from "@/features/payments/types";

/** Подписи админки: она только на русском, словарь сайта ей не нужен. */

export const KIND_LABEL: Record<PaymentKind, string> = {
  donation: "Пожертвование",
  purchase: "Покупка",
};

export const STATUS_LABEL: Record<PaymentStatus, string> = {
  created: "Создан",
  pending: "Ждёт оплаты",
  authorized: "Заблокирован",
  paid: "Оплачен",
  partially_refunded: "Частичный возврат",
  refunded: "Возвращён",
  rejected: "Отклонён",
  canceled: "Отменён",
  failed: "Не начат",
};

export const STATUS_STYLE: Partial<Record<PaymentStatus, string>> = {
  paid: "bg-[var(--color-accent-2-200)] text-[var(--color-accent-2-900)]",
  partially_refunded: "bg-[var(--color-accent-200)] text-[var(--color-accent-900)]",
  refunded: "bg-[var(--color-accent-200)] text-[var(--color-accent-900)]",
  pending: "bg-[var(--color-surface)]",
  authorized: "bg-[var(--color-surface)]",
};

export const PRODUCT_KIND_LABEL: Record<ProductKind, string> = {
  source_code: "Исходный код",
  script: "Скрипт",
  archive: "Архив",
  template: "Шаблон",
  dataset: "Набор данных",
  other: "Другое",
};
