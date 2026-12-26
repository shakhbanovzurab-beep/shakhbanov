"use client";

import { useEffect, useState } from "react";

import { CommentSection } from "@/features/comments/components/CommentSection";
import { composerLabels } from "@/features/comments/labels";
import { useViewer } from "@/features/auth/hooks/useViewer";
import { useLeo } from "@/features/leo/components/LeoProvider";
import { SelectionMenu } from "@/features/notes/components/SelectionMenu";
import { ReactionBar } from "@/features/reactions/components/ReactionBar";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath, loginPath } from "@/shared/lib/locale-path";

type ReactionsPayload = { counts: Record<string, number>; my_reactions: string[] };

type ArticleInteractionsProps = {
  postId: string;
  /** Путь материала без префикса языка: `/blog/…` или `/news/…` (D-09). */
  postHref: string;
  locale: Locale;
};

/**
 * Клиентская часть страницы статьи: реакции, заметки из выделения и
 * связь с Leo. Реакции подгружаются после гидратации — они не нужны
 * поисковым роботам и не должны задерживать первый байт.
 */
export function ArticleInteractions({ postId, postHref, locale }: ArticleInteractionsProps) {
  // Профиль читателя запрашивается здесь, а не приходит пропом с сервера:
  // серверный вызов переводил страницу статьи в динамический рендер.
  const { user } = useViewer();
  const isAuthenticated = user !== null;
  const viewer = user ? { name: user.display_name, avatarUrl: user.avatar_url } : null;
  const t = getDictionary(locale);
  const { actions } = useLeo();
  const [reactions, setReactions] = useState<ReactionsPayload | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    fetch(`/api/v1/posts/${postId}/reactions`, { signal: controller.signal })
      .then((response) => (response.ok ? (response.json() as Promise<ReactionsPayload>) : null))
      .then((payload) => {
        if (payload) setReactions(payload);
      })
      .catch(() => {
        // Сеть недоступна: статья остаётся читаемой, просто без панели реакций.
      });

    return () => controller.abort();
  }, [postId]);

  return (
    <>
      <SelectionMenu
        postId={postId}
        saveLabel={t.selSave}
        askLabel={t.selAsk}
        labels={{ saved: t.noteSaved, duplicate: t.noteDuplicate, failed: t.noteFailed }}
        canSaveNote={isAuthenticated}
        // Выделенное прикрепляется к полю ввода, а не уходит вопросом само.
        // Прежде отсюда отправлялось «Объясни этот фрагмент: «…»», и читатель,
        // выделивший абзац ради «а откуда здесь двойка», получал пересказ
        // абзаца. О чём спрашивать — решает он.
        onAskLeo={actions.attach}
      />
      {reactions ? (
        <ReactionBar
          postId={postId}
          initial={{ counts: reactions.counts, mine: reactions.my_reactions }}
          labels={{ title: t.yourReaction, pick: t.pickReaction, add: t.addReaction }}
          isAuthenticated={isAuthenticated}
          loginHref={loginPath(postHref, locale)}
        />
      ) : null}
      <CommentSection
        postId={postId}
        isAuthenticated={isAuthenticated}
        viewer={viewer}
        loginHref={loginPath(postHref, locale)}
        allCommentsHref={localizedPath(`${postHref}/comments`, locale)}
        labels={{
          ...composerLabels(t),
          comments: t.comments,
          allComments: t.allComments,
          guestPrompt: t.cmtGuestPrompt,
          guestAction: t.cmtGuestAction,
        }}
      />
    </>
  );
}
