"use client";

import { useId } from "react";

import type { UserSettings } from "@/shared/api/account-types";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { Toggle } from "./SettingsControls";

type Category = "push_replies" | "push_reactions" | "push_posts" | "push_account";

/** Порядок: от самого личного к самому общему, безопасность — в конце. */
const CATEGORIES = [
  ["push_replies", "pushReplies", "pushRepliesHint"],
  ["push_reactions", "pushReactions", "pushReactionsHint"],
  ["push_posts", "pushPosts", "pushPostsHint"],
  ["push_account", "pushAccount", "pushAccountHint"],
] as const satisfies readonly (readonly [Category, string, string])[];

/**
 * Категории push: что присылать на все подписанные устройства.
 *
 * Это настройка аккаунта, а не браузера: выбор действует на все подписанные
 * устройства сразу.
 */
export function PushCategories({
  settings,
  locale,
  disabled,
  onChange,
}: {
  settings: UserSettings;
  locale: Locale;
  disabled: boolean;
  onChange: (change: Partial<UserSettings>) => void;
}) {
  const t = getDictionary(locale);
  const titleId = useId();
  return (
    <div role="group" aria-labelledby={titleId}>
      <p id={titleId} className="m-0 mt-2 text-[16px] font-semibold">
        {t.pushCategories}
      </p>
      <p className="m-0 mb-1 max-w-[62ch] text-[13px] opacity-64">{t.pushCategoriesHint}</p>
      {CATEGORIES.map(([field, label, hint]) => (
        <Toggle
          key={field}
          label={t[label]}
          hint={t[hint]}
          value={settings[field]}
          disabled={disabled}
          onChange={(value) => onChange({ [field]: value })}
        />
      ))}
    </div>
  );
}
