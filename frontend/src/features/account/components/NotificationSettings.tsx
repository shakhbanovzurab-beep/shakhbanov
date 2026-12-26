"use client";

import { usePushDevice } from "@/features/notifications/lib/usePushDevice";
import type { UserSettings } from "@/shared/api/account-types";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { PushCategories } from "./PushCategories";
import { PushDevices } from "./PushDevices";
import { PushSetting } from "./PushSetting";
import { Group, Row, Toggle } from "./SettingsControls";
import { WEEKDAYS } from "./settings-options";

const SELECT =
  "rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] px-4 py-2 text-[14px] outline-none focus:border-[var(--color-accent)]";

/**
 * Настройки уведомлений: письма, колокольчик и push.
 *
 * Три канала в одной группе, потому что вопрос у читателя один — «о чём и
 * куда мне сообщать». Push разделён на две части разной природы: подписка
 * принадлежит браузеру (её даёт и отзывает устройство), категории — аккаунту
 * (действуют на все устройства сразу). Категории видны, только когда push
 * где-то включён: без подписанного устройства выбирать нечего, а группа
 * настроек и так длинная.
 */
export function NotificationSettings({
  settings,
  locale,
  isBusy,
  patch,
}: {
  settings: UserSettings;
  locale: Locale;
  isBusy: boolean;
  patch: (change: Partial<UserSettings>) => void;
}) {
  const t = getDictionary(locale);
  const push = usePushDevice();

  return (
    <Group title={t.groupNotifications}>
      <Toggle
        label={t.setDigest}
        hint={t.setDigestHint}
        value={settings.email_digest}
        disabled={isBusy}
        onChange={(value) => patch({ email_digest: value })}
      />
      {settings.email_digest ? (
        <Row label={t.setDigestWhen} hint={t.setDigestWhenHint}>
          <div className="flex flex-wrap gap-2">
            <select
              value={settings.digest_weekday}
              onChange={(event) => patch({ digest_weekday: Number(event.target.value) })}
              aria-label={t.setDigestDay}
              className={SELECT}
            >
              {WEEKDAYS.map((day) => (
                <option key={day} value={day}>
                  {t.weekdays.split(",")[day]}
                </option>
              ))}
            </select>
            <select
              value={settings.digest_hour}
              onChange={(event) => patch({ digest_hour: Number(event.target.value) })}
              aria-label={t.setDigestHour}
              className={SELECT}
            >
              {Array.from({ length: 24 }, (_, hour) => (
                <option key={hour} value={hour}>
                  {String(hour).padStart(2, "0")}:00
                </option>
              ))}
            </select>
          </div>
        </Row>
      ) : null}

      <Toggle
        label={t.setReplies}
        hint={t.setRepliesHint}
        value={settings.reply_notifications}
        disabled={isBusy}
        onChange={(value) => patch({ reply_notifications: value })}
      />
      <Toggle
        label={t.setReplyEmails}
        hint={t.setReplyEmailsHint}
        value={settings.reply_emails}
        disabled={isBusy}
        onChange={(value) => patch({ reply_emails: value })}
      />
      <Toggle
        label={t.setPostNotifications}
        hint={t.setPostNotificationsHint}
        value={settings.post_notifications}
        disabled={isBusy}
        onChange={(value) => patch({ post_notifications: value })}
      />

      <PushSetting push={push} locale={locale} />
      <PushDevices push={push} locale={locale} />
      {push.status === "on" || push.devices.length > 0 ? (
        <PushCategories settings={settings} locale={locale} disabled={isBusy} onChange={patch} />
      ) : null}
    </Group>
  );
}
