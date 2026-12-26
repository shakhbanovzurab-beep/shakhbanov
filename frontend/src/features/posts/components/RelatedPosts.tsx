import Link from "next/link";

import { fetchRelated } from "@/features/posts/api/queries";
import { RELATED_LIMIT } from "@/features/posts/lib/related";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatReadingTime } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

/**
 * Связанные материалы под текстом статьи.
 *
 * Раньше здесь стояла персональная выдача рекомендателя. Она хороша для
 * читателя и бесполезна для перелинковки: набор ссылок разный у каждого, и
 * ссылочный вес по ним не передаётся никуда. Постоянный блок «по теме» —
 * общие теги, затем раздел — виден и человеку, и краулеру одинаково.
 * Персональная выдача осталась там, где ей и место: в боковой колонке.
 */
export async function RelatedPosts({ locale, slug }: { locale: Locale; slug: string }) {
  const t = getDictionary(locale);
  const related = await fetchRelated(slug, RELATED_LIMIT);
  if (related.length === 0) return null;

  return (
    <section className="mt-14">
      <h2 className="m-0 mb-1.5 text-[30px] tracking-[-0.025em]">{t.relatedTitle}</h2>
      <p className="mb-5 text-[14px] opacity-60">{t.relatedHint}</p>
      <div className="flex flex-col gap-0.5">
        {related.map((item) => (
          <Link
            key={item.id}
            href={localizedPath(postPath(item), locale)}
            className="lift flex items-center gap-5 rounded-[16px] border-t border-[var(--color-divider)] px-3.5 py-[18px] hover:bg-[var(--color-surface)]"
          >
            <span className="flex-1">
              <span className="block text-[20px] leading-[1.25] font-bold tracking-[-0.015em]">
                {item.title}
              </span>
              <span className="mt-[5px] block text-[13px] opacity-64">
                {item.category?.name ?? ""} ·{" "}
                {formatReadingTime(item.reading_time_minutes, locale)}
              </span>
            </span>
            <span aria-hidden className="opacity-50">
              →
            </span>
          </Link>
        ))}
      </div>
    </section>
  );
}
