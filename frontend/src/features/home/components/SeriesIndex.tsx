import Link from "next/link";

import type { Locale, SeriesRead } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath } from "@/shared/lib/locale-path";

/** Серии: нумерованный список с числом материалов в каждой. */
export function SeriesIndex({ series, locale }: { series: SeriesRead[]; locale: Locale }) {
  const t = getDictionary(locale);
  return (
    <section className="border-t border-[var(--color-divider)] pt-5">
      <div className="grid gap-14 pt-[52px] @min-[900px]/app:grid-cols-[0.9fr_1.4fr]">
        <div>
          <h2 className="m-0 mb-3.5 text-[38px] tracking-[-0.03em]">{t.seriesTitle}</h2>
          <p className="max-w-[38ch] text-[17px] opacity-78">{t.seriesLead}</p>
        </div>
        <div className="flex flex-col">
          {series.map((item, index) => (
            <Link
              key={item.id}
              href={localizedPath(`/series/${item.slug}`, locale)}
              className="lift flex items-center gap-6 border-t border-[var(--color-divider)] px-[22px] py-6 hover:bg-[var(--color-surface)] hover:pl-8"
            >
              <span className="w-[52px] font-[family-name:var(--font-heading)] text-[30px] opacity-[0.4]">
                {String(index + 1).padStart(2, "0")}
              </span>
              <span className="flex-1">
                <span className="block text-[20px] font-bold tracking-[-0.01em]">
                  {item.title}
                </span>
                <span className="mt-1 block text-[14px] opacity-64">
                  {item.post_count} {t.materials}
                </span>
              </span>
              <span aria-hidden className="text-[19px] opacity-55">
                →
              </span>
            </Link>
          ))}
        </div>
      </div>
    </section>
  );
}
