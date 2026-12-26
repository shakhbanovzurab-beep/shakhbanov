import Link from "next/link";

import { getDictionary } from "@/shared/i18n/dictionary";
import { resolveLocale } from "@/shared/lib/locale";
import { localizedPath } from "@/shared/lib/locale-path";

/**
 * Отрисовка только на запрос.
 *
 * Макет раздела берёт одноразовое число политики содержимого из заголовка
 * запроса, а Next пытался собрать эту страницу заранее — заголовков там нет,
 * и каждый несуществующий адрес отвечал 500 вместо 404. Пятисотка вместо
 * 404 хуже вдвойне: поисковик не убирает адрес из индекса и снижает темп
 * обхода всего сайта.
 */
export const dynamic = "force-dynamic";

/**
 * Страница 404 по макету: крупные цифры шрифтом заголовков акцентным цветом.
 */
export default async function NotFound() {
  const locale = await resolveLocale();
  const t = getDictionary(locale);

  return (
    <div className="shell flex min-h-[60vh] flex-col items-center justify-center py-24 text-center">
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
        className="mt-8 inline-flex h-12 items-center rounded-full bg-[var(--color-accent)] px-7 text-[16px] font-bold text-[var(--color-bg)]"
      >
        {t.toHome}
      </Link>
    </div>
  );
}
