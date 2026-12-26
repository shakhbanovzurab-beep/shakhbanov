"use client";

import type { Locale } from "@/shared/api/types";
import type { ProfileLinkKey } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { NETWORKS, NETWORK_TITLES } from "@/shared/lib/networks";
import { NetworkIcon } from "@/shared/ui/NetworkIcon";

import type { LinkDraft } from "./profile-links";

/** Предел длины ссылки повторяет серверный: форма обязана отказать раньше сервера. */
const LINK_MAX = 200;

/**
 * Что подставить в подсказку поля: короткий пример, а не адрес целиком.
 *
 * Имя в примере обобщённое. Прежде здесь стояло имя владельца сайта, и в
 * пустом поле чужого профиля оно читалось как уже заполненное значение —
 * подсказка выглядела чужой учётной записью, а не образцом.
 */
const LINK_PLACEHOLDER: LinkDraft = {
  telegram: "@username",
  github: "username",
  linkedin: "username",
  x: "@username",
};

/** Поля ссылок на площадки в форме профиля. */
export function ProfileLinksFieldset({
  locale,
  links,
  setLink,
}: {
  locale: Locale;
  links: LinkDraft;
  setLink: (key: ProfileLinkKey, value: string) => void;
}) {
  const t = getDictionary(locale);
  return (
    <fieldset className="m-0 border-0 p-0 @min-[900px]/app:col-span-2">
      <legend className="mb-1.5 block p-0 text-[13px] opacity-74">{t.profileLinks}</legend>
      <div className="grid gap-2.5 @min-[760px]/app:grid-cols-2">
        {NETWORKS.map((key) => (
          <label
            key={key}
            className="flex items-center gap-2.5 rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] px-4 focus-within:border-[var(--color-accent)]"
          >
            <span className="flex-none opacity-60">
              <NetworkIcon network={key} />
            </span>
            <span className="sr-only">{NETWORK_TITLES[key]}</span>
            <input
              name={`link-${key}`}
              value={links[key]}
              onChange={(event) => setLink(key, event.target.value)}
              placeholder={LINK_PLACEHOLDER[key]}
              inputMode="url"
              autoComplete="off"
              spellCheck={false}
              maxLength={LINK_MAX}
              className="min-w-0 flex-1 border-0 bg-transparent py-[13px] text-[15px] outline-none"
            />
          </label>
        ))}
      </div>
      <span className="mt-1.5 block text-[12px] opacity-60">{t.profileLinksHint}</span>
    </fieldset>
  );
}
