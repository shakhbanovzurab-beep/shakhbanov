"use client";

import { useCallback, useState } from "react";

import { saveProfile } from "@/features/account/api/client";
import { DeleteAccount } from "@/features/account/components/DeleteAccount";
import { EmailChange } from "@/features/account/components/EmailChange";
import { errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import type { ProfileLinkKey, User } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { useToast } from "@/shared/ui/Toaster";

import { linksDiffer, linksOf } from "./profile-links";
import { ProfileAvatar } from "./ProfileAvatar";
import { ProfileLinksFieldset } from "./ProfileLinksFieldset";

/** Пределы полей повторяют серверные: форма обязана отказать раньше сервера. */
const NAME_MIN = 2;
const NAME_MAX = 60;
const BIO_MAX = 500;

const FIELD =
  "w-full rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] px-4 py-[13px] text-[15px] outline-none focus:border-[var(--color-accent)]";

/**
 * Профиль: аватар, имя, почта и «о себе».
 *
 * Сохранение пессимистичное намеренно. Имя и описание видны другим людям и
 * проходят проверку на сервере — нормализацию, лимит по видимым знакам,
 * сверку версии. Показать «сохранено» до ответа значило бы иногда показывать
 * это на тексте, который сервер отверг. Оптимистичны здесь только обратимые
 * мелочи: тумблеры настроек и тема.
 *
 * Кнопка сохранения включается, только когда есть что сохранять: форма
 * сравнивает поля с исходными значениями. Это же даёт «отмену» — она
 * возвращает поля к тому, что лежит в профиле, а не к пустоте.
 */
export function ProfileTab({
  user,
  locale,
  onChange,
}: {
  user: User;
  locale: Locale;
  onChange: (next: User) => void;
}) {
  const t = getDictionary(locale);
  const notify = useToast();
  const [isBusy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Черновик помнит, от какой версии профиля он отсчитан. Профиль меняется и
  // рядом с формой — аватаром, подтверждением почты, соседней вкладкой, — и
  // поля должны подхватить новое значение. Сверка идёт во время отрисовки, а
  // не в эффекте: эффект дал бы лишний каскад отрисовок на каждое изменение
  // и один кадр со старым текстом в полях.
  const [draft, setDraft] = useState(() => ({
    base: user.updated_at,
    name: user.display_name,
    bio: user.bio ?? "",
    links: linksOf(user.links),
  }));
  if (draft.base !== user.updated_at) {
    setDraft({
      base: user.updated_at,
      name: user.display_name,
      bio: user.bio ?? "",
      links: linksOf(user.links),
    });
  }

  const setName = (value: string) => setDraft((current) => ({ ...current, name: value }));
  const setBio = (value: string) => setDraft((current) => ({ ...current, bio: value }));
  const setLink = (key: ProfileLinkKey, value: string) =>
    setDraft((current) => ({ ...current, links: { ...current.links, [key]: value } }));

  const trimmedName = draft.name.trim();
  const trimmedBio = draft.bio.trim();
  const isDirty =
    trimmedName !== user.display_name ||
    trimmedBio !== (user.bio ?? "") ||
    linksDiffer(draft.links, linksOf(user.links));
  const nameError =
    trimmedName.length < NAME_MIN
      ? t.nameTooShort
      : trimmedName.length > NAME_MAX
        ? t.nameTooLong
        : null;
  const bioError = trimmedBio.length > BIO_MAX ? t.bioTooLong : null;

  const submit = useCallback(
    async (event: React.FormEvent) => {
      event.preventDefault();
      if (nameError || bioError) return;
      setBusy(true);
      setError(null);
      try {
        const updated = await saveProfile({
          display_name: trimmedName,
          bio: trimmedBio || null,
          // Отправляются все площадки, включая пустые: очищенное поле обязано
          // снять сохранённую ссылку, а не оставить её нетронутой.
          links: draft.links,
          // Версия, поверх которой правим: сервер отвергнет правку, сделанную
          // поверх чужой, вместо того чтобы молча затереть её.
          if_unmodified_since: user.updated_at,
        });
        onChange(updated);
        notify(t.profileSaved);
      } catch (caught) {
        setError(errorMessage(caught, t.profileFailed));
      } finally {
        setBusy(false);
      }
    },
    [
      bioError,
      draft.links,
      nameError,
      notify,
      onChange,
      t.profileFailed,
      t.profileSaved,
      trimmedBio,
      trimmedName,
      user.updated_at,
    ],
  );

  const reset = useCallback(() => {
    setDraft({
      base: user.updated_at,
      name: user.display_name,
      bio: user.bio ?? "",
      links: linksOf(user.links),
    });
    setError(null);
  }, [user.bio, user.display_name, user.links, user.updated_at]);

  return (
    <>
      <ProfileAvatar user={user} locale={locale} onChange={onChange} />

      <form onSubmit={submit} noValidate>
        <div className="grid gap-[18px] @min-[900px]/app:grid-cols-2">
          <label className="block">
            <span className="mb-1.5 block text-[13px] opacity-74">{t.name}</span>
            <input
              name="display_name"
              value={draft.name}
              onChange={(event) => setName(event.target.value)}
              maxLength={NAME_MAX * 2}
              required
              aria-invalid={nameError !== null}
              aria-describedby={nameError ? "profile-name-error" : undefined}
              className={FIELD}
            />
            <span
              id="profile-name-error"
              className="mt-1 block text-[12px] text-[var(--color-danger)] empty:hidden"
            >
              {nameError}
            </span>
          </label>

          <div className="@min-[900px]/app:col-span-2">
            <label className="block">
              <span className="mb-1.5 flex items-baseline justify-between text-[13px] opacity-74">
                <span>{t.about}</span>
                <span aria-hidden>
                  {trimmedBio.length}/{BIO_MAX}
                </span>
              </span>
              <textarea
                name="bio"
                rows={3}
                value={draft.bio}
                onChange={(event) => setBio(event.target.value)}
                maxLength={BIO_MAX * 2}
                aria-invalid={bioError !== null}
                className="w-full resize-y rounded-[22px] border border-[var(--color-divider)] bg-[var(--color-bg)] px-[18px] py-3.5 text-[15px] outline-none focus:border-[var(--color-accent)]"
              />
            </label>
            <span className="mt-1 block text-[12px] text-[var(--color-danger)] empty:hidden">
              {bioError}
            </span>
          </div>

          {/* Ссылки идут после «о себе» и в одном порядке с их показом на
              странице читателя: форма и результат должны совпадать глазами.
              Проверяет адреса сервер — он же приводит их к общему виду, — а
              форма лишь показывает его отказ рядом с кнопкой. */}
          <ProfileLinksFieldset locale={locale} links={draft.links} setLink={setLink} />
        </div>

        <div className="mt-7 flex flex-wrap items-center gap-4">
          <button
            type="submit"
            disabled={isBusy || !isDirty || nameError !== null || bioError !== null}
            aria-busy={isBusy}
            className="lift inline-flex rounded-full bg-[var(--color-accent)] px-7 py-[13px] text-[15px] font-bold text-[var(--color-on-accent)] disabled:opacity-60"
          >
            {isBusy ? t.saving : t.saveBtn}
          </button>
          {isDirty ? (
            <button
              type="button"
              onClick={reset}
              disabled={isBusy}
              className="lift inline-flex rounded-full border border-[var(--color-divider)] px-5 py-[13px] text-[15px] font-bold hover:bg-[var(--color-bg)] disabled:opacity-60"
            >
              {t.cancel}
            </button>
          ) : null}
          <span
            aria-live="polite"
            className="text-[14px] text-[var(--color-danger)] empty:hidden"
          >
            {error}
          </span>
        </div>
      </form>

      <EmailChange user={user} locale={locale} onChange={onChange} />
      <DeleteAccount user={user} locale={locale} />
    </>
  );
}
