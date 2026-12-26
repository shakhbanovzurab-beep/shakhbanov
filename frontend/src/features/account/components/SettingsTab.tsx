"use client";

import { useCallback, useState } from "react";

import { saveProfile, saveSettings } from "@/features/account/api/client";
import { useThemePreference } from "@/features/analytics/components/ThemeToggle";
import { errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import type { Theme, User, UserSettings } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { applyTheme } from "@/shared/lib/theme";
import { IS_MULTILINGUAL } from "@/shared/lib/locales";
import { useToast } from "@/shared/ui/Toaster";

import { Group, Row, Segmented, Toggle } from "./SettingsControls";
import { NotificationSettings } from "./NotificationSettings";
import { COMMON_ZONES } from "./settings-options";

/**
 * Настройки: интерфейс, контент, письма и приватность.
 *
 * Что здесь, а что в «Профиле» и «Безопасности», решает один вопрос: чем
 * управляет настройка. «Профиль» — это то, что видят другие: имя, аватар,
 * «о себе», адрес аккаунта. «Безопасность» — то, чем аккаунт защищён: пароль,
 * сессии, способы входа. «Настройки» — то, как сайт ведёт себя лично со мной:
 * тема, язык, письма, рекомендации, приватность. Тумблеры, стоявшие раньше
 * прямо под формой профиля, переехали сюда именно по этому правилу.
 *
 * Каждый переключатель сохраняется сразу и оптимистично: настройка обратима,
 * и держать читателя у кнопки «сохранить» ради одного тумблера незачем. Отказ
 * сервера возвращает прежнее значение и говорит об этом вслух.
 */
export function SettingsTab({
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
  const preference = useThemePreference();
  const [isBusy, setBusy] = useState(false);

  const patch = useCallback(
    async (change: Partial<UserSettings>) => {
      const previous = user.settings;
      onChange({ ...user, settings: { ...previous, ...change } });
      setBusy(true);
      try {
        const saved = await saveSettings(change);
        onChange({ ...user, settings: saved });
      } catch (caught) {
        onChange({ ...user, settings: previous });
        notify(errorMessage(caught, t.settingsFailed), "error");
      } finally {
        setBusy(false);
      }
    },
    [notify, onChange, t.settingsFailed, user],
  );

  const chooseTheme = useCallback(
    async (next: Theme) => {
      // Тема применяется мгновенно и локально — иначе между нажатием и ответом
      // сервера страница осталась бы в прежней теме, и переключатель выглядел
      // бы сломанным.
      applyTheme(next);
      try {
        onChange(await saveProfile({ theme: next }));
      } catch (caught) {
        notify(errorMessage(caught, t.settingsFailed), "error");
      }
    },
    [notify, onChange, t.settingsFailed],
  );

  const chooseLocale = useCallback(
    async (next: Locale) => {
      try {
        onChange(await saveProfile({ locale: next }));
        notify(t.saved);
      } catch (caught) {
        notify(errorMessage(caught, t.settingsFailed), "error");
      }
    },
    [notify, onChange, t.saved, t.settingsFailed],
  );

  const browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const zones = [...new Set([browserZone, user.settings.timezone, ...COMMON_ZONES])].filter(
    Boolean,
  );

  return (
    <>
      <h2 className="m-0 mb-1.5 text-[26px] tracking-[-0.03em]">{t.settingsTab}</h2>
      <p className="mb-7 max-w-[62ch] text-[14px] opacity-70">{t.settingsLead}</p>

      <Group title={t.groupInterface}>
        <Row label={t.setTheme} hint={t.setThemeHint}>
          <Segmented
            value={preference}
            options={[
              { value: "light", label: t.themeLight },
              { value: "dark", label: t.themeDark },
              { value: "system", label: t.themeSystem },
            ]}
            onChange={(value) => void chooseTheme(value as Theme)}
            groupLabel={t.setTheme}
          />
        </Row>

        {IS_MULTILINGUAL ? (
          <Row label={t.setLanguage} hint={t.setLanguageHint}>
            <Segmented
              value={user.locale}
              options={[
                { value: "ru", label: "Русский" },
                { value: "en", label: "English" },
              ]}
              onChange={(value) => void chooseLocale(value as Locale)}
              groupLabel={t.setLanguage}
            />
          </Row>
        ) : null}

        <Row label={t.setTimezone} hint={t.setTimezoneHint}>
          <select
            value={user.settings.timezone}
            onChange={(event) => void patch({ timezone: event.target.value })}
            aria-label={t.setTimezone}
            className="rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] px-4 py-2 text-[14px] outline-none focus:border-[var(--color-accent)]"
          >
            {zones.map((zone) => (
              <option key={zone} value={zone}>
                {zone}
              </option>
            ))}
          </select>
        </Row>
      </Group>

      <NotificationSettings
        settings={user.settings}
        locale={locale}
        isBusy={isBusy}
        patch={(change) => void patch(change)}
      />

      <Group title={t.groupContent}>
        <Toggle
          label={t.setFeed}
          hint={t.setFeedHint}
          value={user.settings.personalized_feed}
          disabled={isBusy}
          onChange={(value) => void patch({ personalized_feed: value })}
        />
        <p className="mt-1 mb-4 max-w-[62ch] text-[13px] leading-[1.6] opacity-65">
          {t.setFeedExplain}
        </p>
      </Group>

      <Group title={t.groupPrivacy}>
        <Toggle
          label={t.setProfilePublic}
          hint={t.setProfilePublicHint}
          value={user.settings.profile_public}
          disabled={isBusy}
          onChange={(value) => void patch({ profile_public: value })}
        />
        <p className="mt-1 max-w-[62ch] text-[13px] leading-[1.6] opacity-65">{t.privacyNote}</p>
      </Group>
    </>
  );
}
