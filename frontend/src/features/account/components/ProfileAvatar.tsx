"use client";

import { AvatarEditor } from "@/features/account/components/AvatarEditor";
import type { Locale } from "@/shared/api/types";
import type { User } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";

/** Аватар в шапке профиля: редактор с подписями на языке читателя. */
export function ProfileAvatar({
  user,
  locale,
  onChange,
}: {
  user: User;
  locale: Locale;
  onChange: (next: User) => void;
}) {
  const t = getDictionary(locale);
  return (
    <div className="mb-7 border-b border-[var(--color-divider)] pb-7">
      <AvatarEditor
        user={user}
        onChange={onChange}
        labels={{
          change: t.changeAvatar,
          remove: t.removeAvatar,
          hint: t.avatarHint,
          tooBig: t.avatarTooBig,
          badType: t.avatarBadType,
          failed: t.avatarFailed,
          saved: t.avatarSaved,
          removed: t.avatarRemoved,
        }}
      />
    </div>
  );
}
