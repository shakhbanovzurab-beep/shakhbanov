import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { fetchCurrentUser } from "@/features/auth/api/queries";
import { CommentsBoard } from "@/features/comments/components/CommentsBoard";
import { composerLabels } from "@/features/comments/labels";
import { fetchPost } from "@/features/posts/api/queries";
import { getDictionary } from "@/shared/i18n/dictionary";
import { resolveLocale } from "@/shared/lib/locale";
import { localizedPath, loginPath } from "@/shared/lib/locale-path";
import { postPath } from "@/shared/lib/post-path";

export const dynamic = "force-dynamic";

type PageProps = { params: Promise<{ slug: string }> };

/** Обсуждение — производная страница: канонический адрес у самой статьи. */
export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { slug } = await params;
  const [post, locale] = await Promise.all([fetchPost(slug), resolveLocale()]);
  const t = getDictionary(locale);
  if (!post) return { title: t.postNotFound, robots: { index: false } };

  return {
    title: `${t.comments} — ${post.title}`,
    // noindex без canonical на чужой адрес. Пара «не индексируй эту
    // страницу» и «считай её той страницей» противоречива: при склейке
    // сигналов noindex рискует достаться цели, а сама цель — статье.
    robots: { index: false, follow: true },
  };
}

export default async function CommentsPage({ params }: PageProps) {
  const [{ slug }, locale] = await Promise.all([params, resolveLocale()]);
  // Материал — только на языке страницы: обсуждение английской версии живёт
  // под `/en`, русской — в корне, и чужой язык здесь 404 (D-05).
  const [post, user] = await Promise.all([fetchPost(slug), fetchCurrentUser()]);
  if (!post) notFound();

  const t = getDictionary(locale);

  return (
    <CommentsBoard
      postId={post.id}
      postTitle={post.title}
      postHref={localizedPath(postPath(post), locale)}
      authorHrefPrefix={localizedPath("/author", locale)}
      loginHref={loginPath(`${postPath(post)}/comments`, locale)}
      isAuthenticated={user !== null}
      viewer={user ? { name: user.display_name, avatarUrl: user.avatar_url } : null}
      labels={{
        ...composerLabels(t),
        comments: t.comments,
        sort: t.sort,
        newest: t.newest,
        popular: t.popular,
        reply: t.reply,
        empty: t.emptyComments,
        top: t.cmtTop,
        up: t.cmtUp,
        down: t.cmtDown,
        voteGuest: t.cmtVoteGuest,
        voteFailed: t.cmtVoteFailed,
        edit: t.cmtEdit,
        remove: t.cmtRemove,
        removeConfirm: t.cmtRemoveConfirm,
        save: t.cmtSave,
        cancel: t.cmtCancel,
        guestPrompt: t.cmtGuestPrompt,
        guestAction: t.cmtGuestAction,
      }}
    />
  );
}
