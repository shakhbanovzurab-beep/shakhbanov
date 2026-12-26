import Link from "next/link";

import type { CategoryRead, Locale } from "@/shared/api/types";
import { localizedPath } from "@/shared/lib/locale-path";
import { categoryPath } from "@/shared/lib/post-path";

/** Копии ряда: вторая нужна только чтобы лента шла бесшовно. */
const COPIES = [
  { id: "lead", hidden: false },
  { id: "tail", hidden: true },
] as const;

/**
 * Бегущая строка рубрик.
 *
 * Ряд дублируется и сдвигается на половину своей ширины — так лента идёт
 * бесшовно и не требует ни JavaScript, ни измерений в рантайме. Вторая копия
 * скрыта от скринридеров и не участвует в обходе клавиатурой.
 */
export function CategoryMarquee({
  categories,
  locale,
}: {
  categories: CategoryRead[];
  locale: Locale;
}) {
  if (categories.length === 0) return null;

  return (
    <section
      className="overflow-hidden border-b border-[var(--color-divider)] py-[22px]"
      aria-label={locale === "en" ? "Sections" : "Разделы"}
    >
      <div className="flex w-max animate-[marq_38s_linear_infinite] gap-[38px] font-[family-name:var(--font-heading)] text-[16px] tracking-[0.04em] opacity-70">
        {COPIES.map((copy) =>
          categories.map((category) => (
            <span key={`${copy.id}-${category.id}`} className="flex gap-[38px]">
              <Link
                href={localizedPath(categoryPath(category.slug), locale)}
                aria-hidden={copy.hidden}
                tabIndex={copy.hidden ? -1 : undefined}
                className="whitespace-nowrap transition-opacity hover:opacity-100"
              >
                {category.name}
              </Link>
              <span aria-hidden>·</span>
            </span>
          )),
        )}
      </div>
    </section>
  );
}
