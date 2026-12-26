import Link from "next/link";

import type { Locale, TagRead } from "@/shared/api/types";
import { localizedPath } from "@/shared/lib/locale-path";

/**
 * Облако тегов внизу ленты.
 *
 * Ведёт на `/tag/<слаг>`, а не на `/blog?tag=`: у среза по теме должен быть
 * собственный адрес, иначе страницы тегов не существует ни для читателя, ни
 * для поисковика.
 */
export function TagCloud({ tags, locale, title }: { tags: TagRead[]; locale: Locale; title: string }) {
  if (tags.length === 0) return null;

  return (
    <section className="mt-16 border-t border-[var(--color-divider)] pt-8">
      <h2 className="m-0 mb-4 text-[20px] tracking-[-0.02em]">{title}</h2>
      <div className="flex flex-wrap gap-2">
        {tags.map((tag) => (
          <Link
            key={tag.id}
            href={localizedPath(`/tag/${tag.slug}`, locale)}
            className="lift rounded-full border border-[var(--color-divider)] px-[15px] py-2 text-[13px] font-semibold hover:border-[var(--color-accent)]"
          >
            {tag.name}
            <span className="ml-2 font-mono text-[12px] opacity-55">{tag.post_count}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}
