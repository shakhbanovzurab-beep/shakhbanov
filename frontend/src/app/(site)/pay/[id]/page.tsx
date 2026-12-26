import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { PaymentResult } from "@/features/payments/components/PaymentResult";
import { getDictionary } from "@/shared/i18n/dictionary";
import { resolveLocale } from "@/shared/lib/locale";

/** Персональная и интерактивная: без индекса и без кэша (см. `support/page.tsx`). */
export const dynamic = "force-dynamic";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function generateMetadata(): Promise<Metadata> {
  const t = getDictionary(await resolveLocale());
  return { title: t.payEyebrow, robots: { index: false, follow: false } };
}

/**
 * Страница возврата с формы банка (SuccessURL и FailURL ведут сюда).
 *
 * Параметр `result` из адреса намеренно не читается: открыть адрес успеха
 * может кто угодно, а итог платежа знает только сервер.
 */
export default async function PaymentPage({ params }: { params: Promise<{ id: string }> }) {
  const [{ id }, locale] = await Promise.all([params, resolveLocale()]);
  if (!UUID.test(id)) notFound();
  const t = getDictionary(locale);

  return (
    <div className="mx-auto max-w-[760px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <p className="mb-4 text-[12px] tracking-[0.2em] uppercase opacity-64">{t.payEyebrow}</p>
      <h1 className="sr-only">{t.payEyebrow}</h1>
      <PaymentResult paymentId={id} locale={locale} />
    </div>
  );
}
