import Link from "next/link";

import { chipHref, type Filters } from "@/features/posts/lib/blog-filters";
import type { CategoryRead, Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

/** Чипы разделов: они же — точки входа краулера в /category. */
export function CategoryFilters({
  categories,
  active,
  path,
  label,
  locale,
}: {
  categories: CategoryRead[];
  active: string | undefined;
  path: (patch: Partial<Filters>) => string;
  label: string;
  locale: Locale;
}) {
  return (
    <div className="mb-3.5 flex flex-wrap gap-2">
      <CategoryChip href={path({ category: undefined })} isActive={!active}>
        {label}
      </CategoryChip>
      {categories.map((category) => (
        <CategoryChip
          key={category.id}
          href={chipHref(category.slug, path, locale)}
          isActive={active === category.slug}
        >
          {category.name}
        </CategoryChip>
      ))}
    </div>
  );
}

/** Строка сортировки: новые или популярные, и где читатель сейчас в ленте. */
export function SortBar({
  filters,
  path,
  totalPages,
  locale,
}: {
  filters: Filters;
  path: (patch: Partial<Filters>) => string;
  totalPages: number;
  locale: Locale;
}) {
  const t = getDictionary(locale);
  return (
    <div className="flex items-center gap-3.5 border-b border-[var(--color-divider)] py-[18px] text-[14px]">
      <span className="opacity-64">{t.sort}:</span>
      <Link
        href={path({ sort: "new" })}
        className="font-bold"
        style={{ color: filters.sort === "new" ? "var(--color-accent)" : "inherit" }}
      >
        {t.newest}
      </Link>
      <Link
        href={path({ sort: "popular" })}
        className="font-bold"
        style={{ color: filters.sort === "popular" ? "var(--color-accent)" : "inherit" }}
      >
        {t.popular}
      </Link>
      <span className="flex-1" />
      <span className="opacity-64">
        {t.pageWord} {filters.page}/{totalPages}
      </span>
    </div>
  );
}

/** Чип рубрики: пилюля 8/15 с рамкой, акцентная в активном состоянии. */
function CategoryChip({
  href,
  isActive,
  children,
}: {
  href: string;
  isActive: boolean;
  children: React.ReactNode;
}) {
  return (
    <Link
      href={href}
      aria-current={isActive ? "page" : undefined}
      className="lift rounded-full border border-[var(--color-divider)] px-[15px] py-2 text-[13px] font-bold tracking-[0.06em] hover:border-[var(--color-accent)]"
      style={{
        background: isActive ? "var(--color-accent)" : "transparent",
        color: isActive ? "var(--color-bg)" : "inherit",
      }}
    >
      {children}
    </Link>
  );
}
