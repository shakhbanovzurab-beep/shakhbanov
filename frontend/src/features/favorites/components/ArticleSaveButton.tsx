"use client";

import { useViewer } from "@/features/auth/hooks/useViewer";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { FavoriteButton, type SaveButtonSize } from "./FavoriteButton";

/**
 * Кнопка «сохранить» под заголовком статьи.
 *
 * Обёртка нужна ровно для одного: узнать, вошёл ли читатель, не сделав
 * страницу статьи динамической. Профиль запрашивается после гидратации — так
 * же, как реакции и форма комментария; сама статья остаётся общей для всех и
 * кэшируемой.
 */
export function ArticleSaveButton({
  postId,
  locale,
  size,
}: {
  postId: string;
  locale: Locale;
  size?: SaveButtonSize;
}) {
  const { user, loading } = useViewer();
  const t = getDictionary(locale);

  return (
    <FavoriteButton
      postId={postId}
      isGuest={!loading && user === null}
      size={size}
      labels={{
        save: t.saveBtn,
        saved: t.savedBtn,
        guest: t.favGuest,
        failed: t.favFailed,
      }}
    />
  );
}
