import Link from "next/link";

import { getDictionary } from "@/shared/i18n/dictionary";
import { fontVariables } from "@/shared/lib/fonts";
import { resolveLocale } from "@/shared/lib/locale";
import { localizedPath } from "@/shared/lib/locale-path";

import "./globals.css";

/**
 * Маршрут 404 отрисовывается на запрос, а не собирается заранее.
 *
 * Макет раздела берёт из заголовков язык и одноразовое число политики
 * содержимого. Предсобранная страница, потрогавшая заголовки в момент
 * запроса, для Next — переход «из статики в динамику», и он отвечает 500.
 * Пока язык был один, заголовки не читались вовсе, и это молчало.
 */
export const dynamic = "force-dynamic";

/**
 * Глобальная 404.
 *
 * Отдаётся для адресов, не попавших ни в одну группу маршрутов, поэтому
 * рисует собственные html и body: корневого макета у неё нет.
 *
 * Язык — тот же, что у адреса: под `/en` и `lang`, и текст, и ссылка домой
 * английские. Русская 404 на английском адресе — тот же ложный сигнал
 * языка, что и русская статья под `/en` (T-60).
 */
export default async function GlobalNotFound() {
  const locale = await resolveLocale();
  const t = getDictionary(locale);
  return (
    <html lang={locale} className={fontVariables}>
      <body className="min-h-dvh">
        <main className="flex min-h-dvh flex-col items-center justify-center px-5 py-24 text-center">
          <p
            aria-hidden
            className="font-[family-name:var(--font-heading)] text-[64px] leading-none font-bold text-[var(--color-accent)]"
          >
            404
          </p>
          <h1 className="mt-6 text-[clamp(28px,4vw,44px)] leading-tight">{t.notFound}</h1>
          <p className="mt-4 max-w-[42ch] text-[16px] opacity-70">{t.notFoundLead}</p>
          <Link
            href={localizedPath("/", locale)}
            className="mt-8 inline-flex h-12 items-center rounded-full bg-[var(--color-accent)] px-7 text-[16px] font-bold text-[var(--color-on-accent)]"
          >
            {t.toHome}
          </Link>
        </main>
      </body>
    </html>
  );
}
