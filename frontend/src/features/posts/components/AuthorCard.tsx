import Link from "next/link";

import type { AuthorBrief, Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath } from "@/shared/lib/locale-path";
import { Avatar } from "@/shared/ui/Avatar";

/** Карточка автора под статьёй: портрет, имя, о себе и ссылка на все материалы. */
export function AuthorCard({ author, locale }: { author: AuthorBrief; locale: Locale }) {
  const t = getDictionary(locale);
  const path = (href: string) => localizedPath(href, locale);
  return (
    <div className="mt-8 grid items-center gap-[22px] rounded-[28px] border border-[var(--color-divider)] p-7 @min-[900px]/app:grid-cols-[auto_1fr]">
      <Avatar
        name={author.display_name}
        src={author.avatar_url}
        size={76}
        tone="bg-[var(--color-accent-2-200)] text-[var(--color-accent-2-800)]"
      />
      <div>
        <p className="font-[family-name:var(--font-heading)] text-[21px] tracking-[-0.02em]">
          {author.display_name}
        </p>
        <p className="mt-1.5 mb-3 text-[16px] leading-[1.5] opacity-78">
          {author.bio ?? t.authorBlurb}
        </p>
        <Link
          href={path(`/author/${author.slug}`)}
          className="text-[14px] font-bold text-[var(--color-accent)]"
        >
          {t.allByAuthor} →
        </Link>
      </div>
    </div>
  );
}
