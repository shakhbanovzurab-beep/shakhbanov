import { KIND_LABEL } from "@/features/payments/admin/labels";
import type { PaymentSummary } from "@/features/payments/admin/queries";
import { formatRub } from "@/features/payments/lib/money";

/**
 * Сводка: пожертвования и покупки отдельными карточками. Общего «оборота»
 * нет намеренно — у этих денег разный налоговый и бухгалтерский смысл.
 */
export function PaymentSummaryCards({ summary }: { summary: PaymentSummary }) {
  if (summary.totals.length === 0) {
    return <p className="mb-6 text-[14px] opacity-70">Платежей ещё не было.</p>;
  }
  return (
    <div className="mb-8 grid gap-4 md:grid-cols-2">
      {summary.totals.map((row) => (
        <section
          key={row.kind}
          aria-label={KIND_LABEL[row.kind]}
          className="rounded-2xl border border-[var(--color-divider)] p-5"
        >
          <p className="m-0 mb-2 text-[12px] tracking-[0.1em] uppercase opacity-70">
            {KIND_LABEL[row.kind]}
          </p>
          <p className="m-0 font-mono text-[28px] font-bold tabular-nums">{formatRub(row.net, "ru")} ₽</p>
          <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-[13px] tabular-nums">
            <dt className="opacity-64">Оплачено</dt>
            <dd className="m-0 text-right">
              {row.paid_count} · {formatRub(row.gross, "ru")} ₽
            </dd>
            <dt className="opacity-64">Возвращено</dt>
            <dd className="m-0 text-right">{formatRub(row.refunded, "ru")} ₽</dd>
            <dt className="opacity-64">Ждут оплаты</dt>
            <dd className="m-0 text-right">{row.open_count}</dd>
            <dt className="opacity-64">Не состоялись</dt>
            <dd className="m-0 text-right">{row.failed_count}</dd>
          </dl>
          <ul className="mt-4 mb-0 list-none space-y-1 p-0 text-[12px] tabular-nums opacity-70">
            {summary.months
              .filter((month) => month.kind === row.kind)
              .slice(0, 6)
              .map((month) => (
                <li key={month.month} className="flex justify-between">
                  <span>{month.month}</span>
                  <span>
                    {month.paid_count} · {formatRub(month.net, "ru")} ₽
                  </span>
                </li>
              ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
