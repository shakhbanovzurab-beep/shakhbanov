import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ApiError } from "@/shared/api/client";
import { fetchAuthor } from "@/features/auth/api/queries";
import { fetchPosts } from "@/features/posts/api/queries";
import { getDictionary } from "@/shared/i18n/dictionary";
import { JsonLd } from "@/shared/ui/JsonLd";
import { formatDate, formatNumber, formatReadingTime } from "@/shared/lib/format";
import { resolveLocale } from "@/shared/lib/locale";
import { localizedPath } from "@/shared/lib/locale-path";
import { absoluteUrl, alternates, ogImage } from "@/shared/lib/seo";
import { isCanonicalSlug } from "@/shared/lib/slug";
import { NETWORKS, NETWORK_TITLES } from "@/shared/lib/networks";
import { NetworkIcon } from "@/shared/ui/NetworkIcon";
import { postPath } from "@/shared/lib/post-path";

export const revalidate = 300;

// Страница автора остаётся серверным рендером на запрос: списка авторов в API
// нет, а карточка материала его не содержит, поэтому набор адресов на сборке
// неизвестен и Next не переводит сегмент в инкрементальную статику.
// Исправляется отдельной ручкой со списком авторов; страниц здесь единицы,
// поэтому на кэш сайта это почти не влияет.

type PageProps = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const [{ slug }, locale] = await Promise.all([params, resolveLocale()]);
  const t = getDictionary(locale);
  if (!isCanonicalSlug(slug)) return { title: t.notFound, robots: { index: false } };
  try {
    const author = await fetchAuthor(slug);
    const description = author.bio ?? t.authorDescribe.replace("{name}", author.display_name);
    return {
      title: author.display_name,
      description,
      alternates: alternates(`/author/${author.slug}`, locale),
      openGraph: { type: "profile", title: author.display_name, description, images: [ogImage(locale)] },
    };
  } catch {
    return { title: t.notFound, robots: { index: false } };
  }
}

export default async function AuthorPage({ params }: PageProps) {
  const [{ slug }, locale] = await Promise.all([params, resolveLocale()]);
  const t = getDictionary(locale);
  // Слаг неканоничной формы автором быть не может: API ответил бы 422.
  if (!isCanonicalSlug(slug)) notFound();

  let author;
  try {
    author = await fetchAuthor(slug);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound();
    throw error;
  }

  // Именно материалы этого автора: без фильтра страница повторяла ленту
  // блога целиком и была для поисковика дублем /blog.
  const posts = await fetchPosts({ author: author.slug, limit: 24 });

  const joinedYear = String(new Date(author.joined_at).getUTCFullYear());

  // Ссылки идут в том порядке, в каком объявлены площадки, а не в каком их
  // вернул сервер: страница не должна перестраиваться от того, что читатель
  // заполнил поля в другой раз и в другом порядке.
  const links = NETWORKS.filter((key) => author.links[key]);

  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "ProfilePage",
    mainEntity: {
      "@type": "Person",
      name: author.display_name,
      description: author.bio ?? undefined,
      image: author.avatar_url ?? undefined,
      url: absoluteUrl(`/author/${author.slug}`, locale),
      // Подтверждённые профили того же человека: поисковик связывает их в
      // одну сущность, а не считает однофамильцами.
      sameAs: links.length > 0 ? links.map((key) => author.links[key]) : undefined,
    },
  };

  return (
    <main className="mx-auto max-w-[1320px] px-10 pt-16 pb-[120px] @max-[900px]/app:px-5">
      <JsonLd data={jsonLd} />
      <div className="grid items-start gap-14 @min-[900px]/app:grid-cols-[300px_1fr]">
        <div className="aspect-square w-full overflow-hidden rounded-[40px] bg-[var(--color-surface)]">
          {author.avatar_url ? (
            <Image
              src={author.avatar_url}
              alt=""
              width={300}
              height={300}
              className="washed size-full object-cover"
            />
          ) : null}
        </div>

        <div>
          <h1 className="m-0 text-[clamp(44px,5.2vw,80px)] tracking-[-0.035em] @max-[900px]/app:text-[clamp(40px,13cqw,72px)]">
            {author.display_name}
          </h1>
          {author.bio ? (
            <p className="mt-5 max-w-[56ch] text-[20px] leading-[1.6] opacity-80">{author.bio}</p>
          ) : null}

          {links.length > 0 ? (
            <ul className="m-0 mt-6 flex list-none flex-wrap gap-2.5 p-0">
              {links.map((key) => (
                <li key={key}>
                  <a
                    href={author.links[key]}
                    // `me` — тот же сигнал принадлежности профиля, что и
                    // `sameAs` в разметке, только для тех, кто читает HTML.
                    // `noopener`: ссылку писал читатель, и открытая вкладка не
                    // должна получить доступ к нашей.
                    rel="me nofollow noopener noreferrer"
                    target="_blank"
                    className="lift flex items-center gap-2 rounded-full border border-[var(--color-divider)] px-[18px] py-2.5 transition-colors hover:bg-[var(--color-surface)]"
                  >
                    <span className="flex-none opacity-80">
                      <NetworkIcon network={key} size={19} />
                    </span>
                    <span className="text-[14px] font-bold">{NETWORK_TITLES[key]}</span>
                  </a>
                </li>
              ))}
            </ul>
          ) : null}

          <dl className="mt-[38px] mb-11 flex flex-wrap gap-11">
            {[
              // Счётчики материалов показываются только тому, у кого они есть:
              // у читателя без единой публикации «0 материалов · 0 просмотров»
              // было бы не сведениями о нём, а упрёком.
              ...(author.posts_count > 0
                ? [
                    { label: t.materials, value: String(author.posts_count) },
                    { label: t.views, value: formatNumber(author.total_views, locale) },
                  ]
                : []),
              { label: locale === "en" ? "since" : "с нами с", value: joinedYear },
            ].map((metric) => (
              <div key={metric.label}>
                <dd className="m-0 font-[family-name:var(--font-heading)] text-[44px] leading-none">
                  {metric.value}
                </dd>
                <dt className="text-[13px] tracking-[0.1em] uppercase opacity-64">
                  {metric.label}
                </dt>
              </div>
            ))}
          </dl>

          <div className="flex flex-col">
            {posts.items.map((post) => (
              <Link
                key={post.id}
                href={localizedPath(postPath(post), locale)}
                className="lift flex items-center gap-6 rounded-[18px] border-t border-[var(--color-divider)] px-3.5 py-[22px] hover:bg-[var(--color-surface)]"
              >
                <span className="flex-1">
                  <span className="block text-[20px] font-bold tracking-[-0.015em]">
                    {post.title}
                  </span>
                  <span className="mt-[5px] block text-[13px] opacity-64">
                    {post.category?.name ?? ""} · {formatDate(post.published_at, locale)} ·{" "}
                    {formatReadingTime(post.reading_time_minutes, locale)}
                  </span>
                </span>
                <span aria-hidden className="opacity-50">
                  →
                </span>
              </Link>
            ))}
          </div>
        </div>
      </div>
    </main>
  );
}
