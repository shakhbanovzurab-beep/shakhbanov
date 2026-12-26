import Link from "next/link";
import { notFound } from "next/navigation";

import { KIND_LABEL, STATUS_LABEL } from "@/features/payments/admin/labels";
import { fetchPaymentsOrNull, type PaymentDetail } from "@/features/payments/admin/queries";
import { RefundPanel } from "@/features/payments/admin/RefundPanel";
import { formatRub } from "@/features/payments/lib/money";
import { formatDateTime } from "@/shared/lib/format";

const ADMIN_BASE = (process.env.ADMIN_PATH ?? "/admin").trim();
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const SOURCE: Record<string, string> = {
  init: "создание",
  notification: "уведомление",
  poll: "сверка",
  refund: "возврат",
  admin: "админка",
};

/** Платёж целиком: поля книги, журнал сведений банка, возврат и сверка. */
export default async function AdminPaymentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const payment = await fetchPaymentsOrNull<PaymentDetail>(`/admin/shop/payments/${id}`);
  if (!payment) notFound();

  const refundable = payment.amount - payment.refunded_amount;
  const canRefund = (payment.status === "paid" || payment.status === "partially_refunded") && refundable > 0;
  const facts: [string, string][] = [
    ["Вид", KIND_LABEL[payment.kind]],
    ["Состояние", `${STATUS_LABEL[payment.status]}${payment.provider_status ? ` (банк: ${payment.provider_status})` : ""}`],
    ["Сумма", `${formatRub(payment.amount, "ru")} ₽`],
    ["Возвращено", `${formatRub(payment.refunded_amount, "ru")} ₽`],
    ["Назначение", payment.description],
    ["Почта", payment.email ?? "—"],
    ["Номер в банке", payment.provider_payment_id ?? "—"],
    ["Создан", formatDateTime(payment.created_at, "ru")],
    ["Оплачен", formatDateTime(payment.paid_at, "ru") || "—"],
    ["Ошибка", payment.error_code ? `${payment.error_code} ${payment.error_message ?? ""}` : "—"],
  ];

  return (
    <>
      <p className="mb-4 text-[14px]">
        <Link href={`${ADMIN_BASE}/payments`} className="underline underline-offset-2">
          ← Все платежи
        </Link>
      </p>
      <dl className="mb-6 grid gap-x-6 gap-y-2 text-[15px] md:grid-cols-[200px_1fr]">
        {facts.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="opacity-64">{label}</dt>
            <dd className="m-0 break-all">{value}</dd>
          </div>
        ))}
      </dl>
      {payment.comment ? (
        <blockquote className="mb-6 rounded-2xl bg-[var(--color-surface)] p-5 text-[15px] leading-[1.6] whitespace-pre-line">
          {payment.comment}
        </blockquote>
      ) : null}
      <RefundPanel paymentId={payment.id} refundable={refundable} canRefund={canRefund} />
      <h2 className="mb-3 text-[18px]">Сведения банка</h2>
      <ol className="m-0 list-none divide-y divide-[var(--color-divider)] rounded-2xl border border-[var(--color-divider)] p-0 text-[14px]">
        {payment.events.map((event) => (
          <li key={event.id} className="flex flex-wrap gap-x-4 gap-y-1 px-5 py-3">
            <span className="font-mono opacity-70">{formatDateTime(event.created_at, "ru")}</span>
            <span className="font-bold">{SOURCE[event.source] ?? event.source}</span>
            <span className="font-mono">{event.provider_status ?? "—"}</span>
            {event.amount !== null ? <span className="tabular-nums">{formatRub(event.amount, "ru")} ₽</span> : null}
            <span className={event.applied ? "" : "opacity-64"}>
              {event.applied ? "применено" : (event.note ?? "без изменений")}
            </span>
          </li>
        ))}
      </ol>
    </>
  );
}
