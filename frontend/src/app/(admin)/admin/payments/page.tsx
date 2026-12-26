import Link from "next/link";

import { KIND_LABEL, STATUS_LABEL } from "@/features/payments/admin/labels";
import { PaymentSummaryCards } from "@/features/payments/admin/PaymentSummaryCards";
import { PaymentsTable } from "@/features/payments/admin/PaymentsTable";
import {
  fetchPaymentsOrNull,
  paymentsPath,
  type PaymentPage,
  type PaymentSummary,
} from "@/features/payments/admin/queries";

const ADMIN_BASE = (process.env.ADMIN_PATH ?? "/admin").trim();
const PILL = "rounded-full border px-4 py-2 text-[14px] font-bold transition-colors";
const ACTIVE = "border-transparent bg-[var(--color-text)] text-[var(--color-bg)]";
const IDLE = "border-[var(--color-divider)] hover:bg-[var(--color-surface)]";
const FILTER_STATUSES = ["paid", "pending", "refunded", "partially_refunded", "rejected", "canceled", "failed"] as const;

type SearchParams = Promise<{ kind?: string; status?: string; page?: string }>;

/** Адрес страницы журнала с фильтрами — от секретного пути админки. */
function href(kind?: string, status?: string, page?: number): string {
  return `${ADMIN_BASE}${paymentsPath(kind, status, page).replace("/admin/shop", "")}`;
}

/**
 * Раздел «Платежи»: сводка и журнал. Только для администратора — в журнале
 * почта плательщиков и путь к возврату денег.
 */
export default async function AdminPaymentsPage({ searchParams }: { searchParams: SearchParams }) {
  const params = await searchParams;
  const page = Math.max(1, Number(params.page) || 1);
  const [summary, journal] = await Promise.all([
    fetchPaymentsOrNull<PaymentSummary>("/admin/shop/payments/summary"),
    fetchPaymentsOrNull<PaymentPage>(paymentsPath(params.kind, params.status, page)),
  ]);
  if (!summary || !journal) {
    return <p className="text-[16px] opacity-70">Платежи видит только администратор.</p>;
  }

  return (
    <>
      <PaymentSummaryCards summary={summary} />
      <nav aria-label="Вид платежа" className="mb-3 flex flex-wrap gap-2">
        {([undefined, "donation", "purchase"] as const).map((kind) => (
          <Link key={kind ?? "all"} href={href(kind, params.status)} className={`${PILL} ${params.kind === kind ? ACTIVE : IDLE}`}>
            {kind ? KIND_LABEL[kind] : "Все"}
          </Link>
        ))}
      </nav>
      <nav aria-label="Состояние" className="mb-6 flex flex-wrap gap-2">
        {([undefined, ...FILTER_STATUSES] as const).map((status) => (
          <Link key={status ?? "all"} href={href(params.kind, status)} className={`${PILL} ${params.status === status ? ACTIVE : IDLE}`}>
            {status ? STATUS_LABEL[status] : "Любое состояние"}
          </Link>
        ))}
      </nav>
      <PaymentsTable items={journal.items} base={ADMIN_BASE} />
      {journal.pages > 1 ? (
        <nav aria-label="Страницы" className="mt-6 flex items-center gap-3 text-[14px]">
          {page > 1 ? <Link href={href(params.kind, params.status, page - 1)} className={`${PILL} ${IDLE}`}>Назад</Link> : null}
          <span className="tabular-nums opacity-70">
            {page} из {journal.pages} · всего {journal.total}
          </span>
          {page < journal.pages ? (
            <Link href={href(params.kind, params.status, page + 1)} className={`${PILL} ${IDLE}`}>Дальше</Link>
          ) : null}
        </nav>
      ) : null}
    </>
  );
}
