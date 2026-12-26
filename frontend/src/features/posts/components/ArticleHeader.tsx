import Link from "next/link";

import { ArticleAudio } from "@/features/audio/components/ArticleAudio";
import { ArticleSaveButton } from "@/features/favorites/components/ArticleSaveButton";
import { LiveViews } from "@/features/posts/components/LiveViews";
import type { Locale, PostDetail } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDate, formatReadingTime } from "@/shared/lib/format";
import { localizedPath } from "@/shared/lib/locale-path";
import { ShareButton } from "@/shared/ui/ShareButton";
import { isNews } from "@/shared/lib/post-path";

/** Шапка статьи: крошки, заголовок, подпись автора и действия — слушать, сохранить, поделиться. */
export function ArticleHeader({ post, locale }: { post: PostDetail; locale: Locale }) {
  const t = getDictionary(locale);
  const path = (href: string) => localizedPath(href, locale);
  return (
    <section className="mx-auto max-w-[1320px] px-10 pt-16 pb-10 @max-[900px]/app:px-5">
      <nav
        aria-label={t.breadcrumbs}
        className="mb-[26px] flex flex-wrap items-center gap-3 text-[12px] tracking-[0.16em] uppercase opacity-70"
      >
        <Link href={path("/")}>{t.home}</Link>
        <span aria-hidden>/</span>
        {/* У новости крошки «Главная → Новости», как в её BreadcrumbList (L-05, N-01). */}
        {isNews(post) ? (
          <Link href={path("/news")} className="text-[var(--color-accent)]">
            {t.news}
          </Link>
        ) : (
          <Link href={path("/blog")}>{t.articles}</Link>
        )}
        {post.category && !isNews(post) ? (
          <>
            <span aria-hidden>/</span>
            <Link
              href={path(`/category/${post.category.slug}`)}
              className="text-[var(--color-accent)]"
            >
              {post.category.name}
            </Link>
          </>
        ) : null}
      </nav>

      <h1 className="m-0 max-w-[16ch] text-[clamp(48px,6.6vw,108px)] leading-[0.93] tracking-[-0.04em] @max-[900px]/app:text-[clamp(40px,13cqw,72px)]">
        {post.title}
      </h1>

      <div className="mt-10 grid items-end gap-6 border-b border-[var(--color-divider)] pb-7 @min-[900px]/app:grid-cols-[1fr_auto]">
        <div className="flex flex-wrap items-center gap-[18px]">
          <div className="flex items-center gap-[11px]">
            <span className="grid size-[42px] place-items-center rounded-full bg-[var(--color-accent-2-300)] text-[15px] font-bold text-[var(--color-accent-2-900)]">
              {initials(post.author.display_name)}
            </span>
            <span className="leading-[1.25]">
              <Link
                href={path(`/author/${post.author.slug}`)}
                className="block text-[16px] font-bold"
              >
                {post.author.display_name}
              </Link>
              <time
                dateTime={post.published_at ?? undefined}
                className="block text-[13px] opacity-64"
              >
                {formatDate(post.published_at, locale)}
              </time>
            </span>
          </div>
          <span aria-hidden className="h-[26px] w-px bg-[var(--color-divider)]" />
          <span className="text-[14px] opacity-74">
            {formatReadingTime(post.reading_time_minutes, locale)}
          </span>
          <span className="text-[14px] opacity-74">
            <LiveViews slug={post.slug} fallback={post.stats.views} locale={locale} />
          </span>
          {post.category ? (
            <span className="rounded-full bg-[var(--color-accent-2-200)] px-3 py-[5px] text-[12px] font-bold tracking-[0.06em] text-[var(--color-accent-2-900)]">
              {post.category.name}
            </span>
          ) : null}
        </div>

        <div className="flex flex-wrap gap-2">
          {/* Озвучка есть не у каждого материала и исчезает, когда текст
              правили: пока запись не пересобрана, слушать её нельзя —
              номера предложений сдвинулись, и подсветка встала бы не на ту
              фразу. Поэтому кнопки просто нет, а не она есть и не работает. */}
          {post.audio ? (
            <ArticleAudio
              postId={post.id}
              audio={post.audio}
              locale={locale}
              title={post.title}
              author={post.author.display_name}
            />
          ) : null}
          {/* Кнопка сохраняет материал, а не ведёт на страницу избранного:
              прежде это была ссылка, и добавить что-либо в избранное из
              интерфейса было нельзя вовсе. */}
          <ArticleSaveButton postId={post.id} locale={locale} />
          <ShareButton label={t.share} />
        </div>
      </div>
    </section>
  );
}

/** Две первые буквы имени и фамилии — как в плашке автора у прототипа. */
function initials(name: string): string {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}
