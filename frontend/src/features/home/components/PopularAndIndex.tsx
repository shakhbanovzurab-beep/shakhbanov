import Link from "next/link";

import type { CategoryRead, Locale, PostCard as PostCardData } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatViews } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { categoryPath, postPath } from "@/shared/lib/post-path";

import { SectionHead } from "./SectionHead";

/** Две колонки внизу главной: рейтинг материалов и указатель тем. */
export function PopularAndIndex({
  popular,
  categories,
  locale,
}: {
  popular: PostCardData[];
  categories: CategoryRead[];
  locale: Locale;
}) {
  const t = getDictionary(locale);
  return (
    <section className="grid items-start gap-16 border-t border-[var(--color-divider)] py-16 @min-[900px]/app:grid-cols-2">
      <div>
        <SectionHead title={t.popularTitle} hint={t.popularHint} />
        <div className="flex flex-col">
          {popular.map((post, index) => (
            <Link
              key={post.id}
              href={localizedPath(postPath(post), locale)}
              className="flex items-baseline gap-5 border-t border-[var(--color-divider)] py-4"
            >
              <span className="w-11 flex-none font-[family-name:var(--font-heading)] text-[26px] opacity-45">
                {String(index + 1).padStart(2, "0")}
              </span>
              <span className="flex-1">
                <span className="block text-[19px] leading-[1.3] font-bold tracking-[-0.015em]">
                  {post.title}
                </span>
                <span className="mt-1 block text-[13px] opacity-64">
                  {post.category?.name ?? ""} · {formatViews(post.stats.views, locale)}
                </span>
              </span>
            </Link>
          ))}
        </div>
      </div>

      <div>
        <SectionHead title={t.indexTitle} hint={String(categories.length)} />
        <div className="flex flex-wrap">
          {categories.map((category) => (
            <Link
              key={category.slug}
              href={localizedPath(categoryPath(category.slug), locale)}
              className="flex w-full items-baseline gap-3.5 border-b border-[var(--color-divider)] py-[9px]"
            >
              <span className="flex-1 font-[family-name:var(--font-heading)] text-[17px] tracking-[-0.01em]">
                {category.name}
              </span>
              <span className="font-mono text-[13px] opacity-55">{category.post_count}</span>
            </Link>
          ))}
        </div>
      </div>
    </section>
  );
}
