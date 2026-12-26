import Image from "next/image";
import { notFound, permanentRedirect } from "next/navigation";
import { Suspense } from "react";

import {
  fetchCurrentSlug,
  fetchPost,
  fetchRelated,
  fetchSeriesNeighbours,
} from "@/features/posts/api/queries";
import { ProductOffer } from "@/features/payments/components/ProductOffer";
import { ArticleAside } from "@/features/posts/components/ArticleAside";
import { ArticleBody } from "@/features/posts/components/ArticleBody";
import { ArticleHeader } from "@/features/posts/components/ArticleHeader";
import { AuthorCard } from "@/features/posts/components/AuthorCard";
import { CodeCopyHandler } from "@/features/posts/components/CodeCopyHandler";
import { CodeFoldScript } from "@/features/posts/components/CodeFoldScript";
import { CorrectionNotice } from "@/features/posts/components/CorrectionNotice";
import { MathNotes } from "@/features/posts/components/MathNotes";
import { ReadingProgress } from "@/features/posts/components/ReadingProgress";
import { RelatedPosts } from "@/features/posts/components/RelatedPosts";
import { TableOfContents } from "@/features/posts/components/TableOfContents";
import { RELATED_LIMIT } from "@/features/posts/lib/related";
import { getDictionary } from "@/shared/i18n/dictionary";
import { JsonLd } from "@/shared/ui/JsonLd";
import { requestNonce } from "@/shared/lib/nonce";
import { resolveLocale } from "@/shared/lib/locale";
import { isCanonicalSlug } from "@/shared/lib/slug";
import { localizedPath } from "@/shared/lib/locale-path";
import { PillLink } from "@/shared/ui/Pill";
import { SkeletonGrid } from "@/shared/ui/Skeleton";
import { postPath, type PostSection, postSection } from "@/shared/lib/post-path";

import type { ArticleParams } from "./article-metadata";
import { buildJsonLd } from "./article-schema";
import { ArticleInteractions } from "./interactions";

/*
 * Страница материала, общая для двух разделов: `/blog/{slug}` и `/news/{slug}`
 * (D-09). Маршруты — тонкие обёртки, решающие только, в каком разделе они
 * стоят. Материал, открытый не в своём разделе, уходит в свой одним 301:
 * прежняя ссылка на новость под `/blog` не умирает и не живёт по двум адресам.
 */

export async function ArticleRoute({
  params,
  section,
}: ArticleParams & { section: PostSection }) {
  // Все четыре источника независимы: последовательные await сложили бы
  // свои задержки и отодвинули бы первый байт.
  const [{ slug }, locale, nonce] = await Promise.all([
    params,
    resolveLocale(),
    requestNonce(),
  ]);
  // Слаг неканоничной формы материалом быть не может: спрашивать о нём API
  // незачем, а его 422 превращался бы здесь в 500.
  if (!isCanonicalSlug(slug)) notFound();
  // Материал только на языке страницы: `/en/blog/<статья без английской
  // версии>` — 404, а не английская оболочка с русским текстом (D-05, T-60).
  const post = await fetchPost(slug);
  // Материала по адресу нет — но он мог просто переехать. Проверка идёт
  // только на этой ветке, поэтому рабочие адреса лишнего запроса не платят.
  // Переезд на тот же адрес — не переезд: такой ответ дал бы петлю.
  if (!post) {
    const current = await fetchCurrentSlug(slug);
    if (current && current !== slug) permanentRedirect(localizedPath(`/${section}/${current}`, locale));
    notFound();
  }
  // Материал найден, но по слагу другой языковой версии: по
  // `/en/blog/<русский слаг>` API отдаёт английскую версию той же статьи, и
  // без редиректа она жила бы по двум адресам. Переход — внутри языка. Тот
  // же переход чинит и раздел: новость под `/blog` уходит в `/news`.
  if (post.slug !== slug || postSection(post) !== section) {
    permanentRedirect(localizedPath(postPath(post), locale));
  }

  // На сервере остаётся только то, что одинаково для всех читателей и
  // потому кэшируемо. Персональные рекомендации, профиль читателя и живой
  // счётчик просмотров ушли на клиент: каждый из них переводил маршрут в
  // динамический рендер, а значит отменял кэш страницы целиком.
  const [neighbours, related] = await Promise.all([
    fetchSeriesNeighbours(slug),
    fetchRelated(slug, RELATED_LIMIT),
  ]);
  // Блок «по теме» читают краулеры, и перелинковка обязана быть устойчивой:
  // выдача рекомендателя менялась бы от читателя к читателю и ссылочный вес
  // не передавала.
  const links = related.length > 0 ? related : neighbours;

  const t = getDictionary(locale);
  const path = (href: string) => localizedPath(href, locale);

  const jsonLd = buildJsonLd(post, t, locale);

  return (
    <>
      <JsonLd data={jsonLd} />
      <ReadingProgress postId={post.id} />

      <main className="fu">
        <ArticleHeader post={post} locale={locale} />

        {/* Три колонки макета: оглавление, текст, «похожее» и реклама.
            На ширине ≤900px обе боковины уходят, текст остаётся один.

            Под оглавлением рекламы нет намеренно: левая боковина отдана
            навигации по статье целиком, и блок под ней отъедал место у
            оглавления длинного разбора, ничего не давая читателю. */}
        <section className="mx-auto grid max-w-[1320px] gap-14 px-10 pb-20 @min-[900px]/app:grid-cols-[230px_minmax(0,1fr)_190px] @max-[900px]/app:px-5">
          <aside className="self-stretch @max-[900px]/app:hidden">
            <div className="sticky top-[var(--sticky-aside-top)] flex max-h-[calc(100vh-var(--sticky-aside-top)-20px)] transition-[top] duration-300 ease-[cubic-bezier(.2,.7,.3,1)] flex-col">
              <TableOfContents items={post.toc} title={t.toc} />
            </div>
          </aside>

          <article className="art-body min-w-0 max-w-[68ch]">
            {post.correction ? <CorrectionNotice correction={post.correction} locale={locale} /> : null}

            {post.cover_url ? (
              <div className="relative mb-10 aspect-video overflow-hidden rounded-[28px] bg-[var(--color-surface)]">
                <Image
                  src={post.cover_url}
                  alt=""
                  fill
                  priority
                  sizes="(max-width: 900px) 100vw, 700px"
                  className="washed object-cover"
                />
              </div>
            ) : null}

            <ArticleBody
              html={post.body_html}
              toc={post.toc}
              locale={locale}
              codeLabels={{
                copy: t.codeCopy,
                copied: t.codeCopied,
                fold: t.leoFold,
                unfold: t.leoUnfold,
                hidden: t.codeHidden,
              }}
            />
            <CodeFoldScript nonce={nonce} />
            <CodeCopyHandler />
            <MathNotes />

            {post.tags.length > 0 ? (
              <div className="mt-10 flex flex-wrap gap-2">
                {post.tags.map((tag) => (
                  <PillLink key={tag.id} href={path(`/tag/${tag.slug}`)}>
                    {tag.name}
                  </PillLink>
                ))}
              </div>
            ) : null}

            {/* Материалы к статье: пусто — блока нет вовсе (features/payments). */}
            <Suspense fallback={null}>
              <ProductOffer postId={post.id} postSlug={post.slug} locale={locale} />
            </Suspense>

            <ArticleInteractions postId={post.id} postHref={postPath(post)} locale={locale} />

            <AuthorCard author={post.author} locale={locale} />

            <Suspense fallback={<SkeletonGrid count={3} label={t.relatedTitle} />}>
              <RelatedPosts locale={locale} slug={post.slug} />
            </Suspense>
          </article>

          <ArticleAside postId={post.id} links={links} locale={locale} />
        </section>
      </main>
    </>
  );
}

