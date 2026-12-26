import Link from "next/link";

import type { Locale, PostCard as PostCardData } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDate } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

import { SectionHead } from "./SectionHead";

/** «Из архива»: давние материалы строками в три колонки. */
export function ArchiveSection({ posts, locale }: { posts: PostCardData[]; locale: Locale }) {
  const t = getDictionary(locale);
  return (
    <section className="mt-16 border-t border-[var(--color-divider)] pt-16">
      <SectionHead title={t.archiveTitle} hint={t.archiveHint}>
        <span className="flex-1" />
        <Link
          href={localizedPath("/blog", locale)}
          className="text-[14px] font-bold text-[var(--color-accent-700)]"
        >
          {t.allArticles} →
        </Link>
      </SectionHead>
      <div className="grid gap-[26px] @min-[760px]/app:grid-cols-2 @min-[900px]/app:grid-cols-3">
        {posts.map((post) => (
          <ArchiveRow key={post.id} post={post} locale={locale} />
        ))}
      </div>
    </section>
  );
}

/** Строка «Из архива»: дата моноширинным, заголовок и рубрика. */
function ArchiveRow({ post, locale }: { post: PostCardData; locale: Locale }) {
  return (
    <Link
      href={localizedPath(postPath(post), locale)}
      className="lift flex items-baseline gap-4 border-t border-[var(--color-divider)] py-[18px]"
    >
      <span className="font-mono text-[12px] whitespace-nowrap opacity-55">
        {formatDate(post.published_at, locale)}
      </span>
      <span>
        <span className="block text-[17px] leading-[1.3] font-semibold">{post.title}</span>
        <span className="mt-1.5 block text-[12px] tracking-[0.06em] opacity-55">
          {post.category?.name ?? ""}
        </span>
      </span>
    </Link>
  );
}
