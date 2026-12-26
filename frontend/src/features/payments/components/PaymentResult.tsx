"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { downloadHref, fetchPaymentStatus } from "@/features/payments/api/client";
import { ApiError } from "@/shared/api/browser";
import { SETTLED, type PaymentStatusOut } from "@/features/payments/types";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath } from "@/shared/lib/locale-path";

/** Паузы между опросами, мс: сначала часто, потом реже. Дальше — последняя. */
const POLL_STEPS = [1500, 2000, 3000, 5000, 8000];
/** После стольких опросов страница перестаёт спрашивать сама. */
const POLL_LIMIT = 40;

const BUTTON =
  "lift inline-flex rounded-full bg-[var(--color-accent)] px-7 py-3 text-[15px] font-bold text-[var(--color-on-accent)]";
const SECONDARY =
  "lift inline-flex rounded-full border border-[var(--color-divider)] px-6 py-3 text-[15px] font-bold hover:bg-[var(--color-surface)]";

type View = { state: "loading" } | { state: "missing" } | { state: "ready"; payment: PaymentStatusOut };

/**
 * Итог оплаты после возврата с формы банка.
 *
 * Возврат на страницу ничего не доказывает: адрес успеха открывается и без
 * оплаты. Поэтому страница верит только серверу, а сервер — только
 * подписанному уведомлению банка или своему запросу GetState. Пока итога
 * нет, страница спрашивает снова — с нарастающей паузой.
 */
export function PaymentResult({ paymentId, locale }: { paymentId: string; locale: Locale }) {
  const t = getDictionary(locale);
  const [view, setView] = useState<View>({ state: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    let round = 0;
    const poll = () => {
      fetchPaymentStatus(paymentId, controller.signal).then(
        (payment) => {
          setView({ state: "ready", payment });
          if (!SETTLED.has(payment.status) && round < POLL_LIMIT) schedule();
        },
        (error: unknown) => {
          if (controller.signal.aborted) return;
          // 404 — платежа нет; остальное (сеть, 5xx) временно, опрос продолжается.
          if (error instanceof ApiError && error.status === 404) setView({ state: "missing" });
          else schedule();
        },
      );
    };
    const schedule = () => {
      timer = window.setTimeout(poll, POLL_STEPS[Math.min(round, POLL_STEPS.length - 1)]);
      round += 1;
    };
    poll();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [paymentId]);

  if (view.state === "loading") {
    return <div role="status" aria-label={t.payPendingTitle} className="skeleton h-[180px] rounded-[28px]" />;
  }
  if (view.state === "missing") {
    return <Outcome title={t.payFailedTitle} lead={t.payNotFound} />;
  }

  const { payment } = view;
  const retry = payment.kind === "donation" ? localizedPath("/support", locale) : "/";
  switch (payment.status) {
    case "paid":
    case "partially_refunded":
      return (
        <Outcome
          title={t.payPaidTitle}
          lead={payment.kind === "donation" ? t.payPaidDonation : t.payPaidPurchase}
        >
          {payment.purchase_id ? (
            <a href={downloadHref(payment.purchase_id)} className={BUTTON}>
              {t.payDownload}
            </a>
          ) : null}
          {payment.kind === "purchase" ? (
            <Link href={`${localizedPath("/account", locale)}?tab=purchases`} className={SECONDARY}>
              {t.payToPurchases}
            </Link>
          ) : (
            <Link href={localizedPath("/", locale)} className={SECONDARY}>
              {t.payToHome}
            </Link>
          )}
        </Outcome>
      );
    case "refunded":
      return <Outcome title={t.payRefundedTitle} lead={t.payRefundedLead} />;
    case "rejected":
    case "canceled":
    case "failed":
      return (
        <Outcome title={t.payFailedTitle} lead={t.payFailedLead}>
          <Link href={retry} className={BUTTON}>
            {t.payTryAgain}
          </Link>
        </Outcome>
      );
    default:
      return <Outcome title={t.payPendingTitle} lead={t.payPendingLead} busy />;
  }
}

function Outcome({
  title,
  lead,
  busy = false,
  children,
}: {
  title: string;
  lead: string;
  busy?: boolean;
  children?: React.ReactNode;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-busy={busy}
      className="rounded-[28px] border border-[var(--color-divider)] bg-[var(--color-surface)] px-7 py-8"
    >
      <h2 className="m-0 mb-3 text-[24px] leading-[1.25] tracking-[-0.02em]">{title}</h2>
      <p className="m-0 max-w-[56ch] text-[16px] leading-[1.65] opacity-78">{lead}</p>
      {children ? <div className="mt-6 flex flex-wrap gap-3">{children}</div> : null}
    </div>
  );
}
