"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";

import { logout } from "@/features/account/api/client";
import { forgetThisDevice } from "@/features/notifications/lib/push-actions";
import { forgetViewer } from "@/features/auth/hooks/useViewer";
import { LegalLink } from "@/features/legal/components/LegalLink";
import { CommentsTab } from "@/features/account/components/CommentsTab";
import { NotesTab } from "@/features/account/components/NotesTab";
import { NotificationsTab } from "@/features/account/components/NotificationsTab";
import { PurchasesTab } from "@/features/payments/components/PurchasesTab";
import { ProfileTab } from "@/features/account/components/ProfileTab";
import { SavedTab } from "@/features/account/components/SavedTab";
import { SecurityTab } from "@/features/account/components/SecurityTab";
import { SettingsTab } from "@/features/account/components/SettingsTab";
import { UnreadCount } from "@/features/account/components/UnreadCount";
import { WelcomeConfetti } from "@/features/account/components/WelcomeConfetti";
import { openTab, useActiveTab } from "@/features/account/lib/tabs-navigation";
import { TABS, TAB_LABELS, type TabKey } from "@/features/account/lib/tabs";
import type { Locale } from "@/shared/api/types";
import type { User } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath } from "@/shared/lib/locale-path";
import { useToast } from "@/shared/ui/Toaster";

/**
 * Каркас кабинета: навигация слева, раздел справа.
 *
 * Разделы переключаются без перезагрузки страницы. Раньше каждая вкладка была
 * отдельным серверным рендером всего кабинета: переход между «Профилем» и
 * «Заметками» перезапрашивал профиль, заметки и разметку целиком.
 *
 * Открытый раздел живёт в адресе, а не в состоянии компонента: см.
 * `useActiveTab`. Профиль, наоборот, живёт здесь — его правят несколько
 * разделов (аватар и почта в «Профиле», тема в «Настройках»), и держать его
 * копию в каждом значило бы показывать в шапке старое имя после
 * переименования.
 *
 * На узкой ширине навигация превращается в горизонтальную ленту чипов — тем
 * же приёмом, что и разделы сайта в шапке. Это не урезанная версия: разделы
 * те же и все доступны.
 *
 * На широкой она прилипает к верху и остаётся на месте, пока длинный список —
 * заметки, уведомления, комментарии — уезжает под ней. Тем же отступом, что и
 * боковые колонки статьи: пока шапка на экране, навигация стоит под ней,
 * когда шапка уезжает — занимает её место.
 */
export function AccountShell({
  user,
  locale,
  initialTab,
}: {
  user: User;
  locale: Locale;
  initialTab: TabKey;
}) {
  const tab = useActiveTab(initialTab);
  // Профиль с сервера — снимок для первого кадра, дальше им владеет кабинет:
  // его правят аватар и почта в «Профиле» и тема в «Настройках». Ленивый
  // инициализатор здесь обязателен по смыслу — новое
  // значение пропа не должно затирать несохранённую правку.
  const [profile, setProfile] = useState(() => user);
  const router = useRouter();
  const notify = useToast();
  const t = getDictionary(locale);

  const signOut = useCallback(async () => {
    // Подписка push принадлежит браузеру, а не сеансу: без этого общий
    // компьютер продолжал бы показывать ответы вышедшего читателя.
    await forgetThisDevice();
    try {
      await logout();
    } catch {
      // Cookie гасит сервер, но выход обязан закончиться выходом даже тогда,
      // когда сеть отвалилась на полпути.
    }
    // Общий кэш профиля переживает навигацию внутри приложения: без сброса
    // шапка показывала бы аватар вышедшего читателя до перезагрузки страницы.
    forgetViewer();
    notify(t.loggedOut);
    router.replace(localizedPath("/", locale));
    router.refresh();
  }, [locale, notify, router, t.loggedOut]);

  return (
    <main className="mx-auto max-w-[1320px] px-10 pt-14 pb-[120px] @max-[900px]/app:px-5">
      <WelcomeConfetti message={t.authWelcome} />
      <h1 className="m-0 mb-[34px] text-[52px] tracking-[-0.035em] @max-[900px]/app:text-[clamp(28px,8cqw,40px)]">
        {t.account}
      </h1>

      <div className="grid items-start gap-11 @min-[900px]/app:grid-cols-[250px_1fr]">
        <nav
          aria-label={t.account}
          className="flex flex-col gap-1 @min-[900px]/app:sticky @min-[900px]/app:top-[var(--sticky-aside-top)] @min-[900px]/app:max-h-[calc(100vh-var(--sticky-aside-top)-20px)] @min-[900px]/app:overflow-y-auto @min-[900px]/app:transition-[top] @min-[900px]/app:duration-300 @min-[900px]/app:ease-[cubic-bezier(.2,.7,.3,1)] @max-[900px]/app:flex-row @max-[900px]/app:gap-2 @max-[900px]/app:overflow-x-auto @max-[900px]/app:pb-2"
        >
          {TABS.map((key) => {
            const isActive = key === tab;
            return (
              <button
                key={key}
                type="button"
                onClick={() => openTab(key)}
                aria-current={isActive ? "page" : undefined}
                className="lift flex items-center justify-between gap-3 rounded-[16px] px-4 py-3 text-left text-[15px] font-semibold whitespace-nowrap hover:bg-[var(--color-surface)]"
                style={{
                  background: isActive ? "var(--color-surface)" : "transparent",
                  color: isActive ? "var(--color-accent-700)" : "inherit",
                }}
              >
                {t[TAB_LABELS[key]]}
                {key === "notifications" ? <UnreadCount /> : null}
              </button>
            );
          })}
          <button
            type="button"
            onClick={() => void signOut()}
            className="lift mt-[18px] rounded-[16px] px-4 py-3 text-left text-[15px] font-semibold whitespace-nowrap text-[var(--color-accent-700)] hover:bg-[var(--color-surface)] @max-[900px]/app:mt-0"
          >
            {t.logout}
          </button>
        </nav>

        <section className="rounded-[32px] bg-[var(--color-surface)] p-[34px] @max-[760px]/app:p-5">
          {tab === "profile" ? (
            <ProfileTab user={profile} locale={locale} onChange={setProfile} />
          ) : null}
          {tab === "notifications" ? (
            <NotificationsTab locale={locale} />
          ) : null}
          {tab === "comments" ? <CommentsTab locale={locale} /> : null}
          {tab === "notes" ? <NotesTab locale={locale} /> : null}
          {tab === "saved" ? <SavedTab locale={locale} /> : null}
          {tab === "purchases" ? <PurchasesTab locale={locale} /> : null}
          {tab === "settings" ? (
            <SettingsTab user={profile} locale={locale} onChange={setProfile} />
          ) : null}
          {tab === "security" ? (
            <SecurityTab user={profile} locale={locale} />
          ) : null}
        </section>
      </div>

      <p className="mt-6 text-[13px] opacity-60">
        <LegalLink slug="privacy" locale={locale} className="underline">
          {t.privacyLink}
        </LegalLink>
      </p>
    </main>
  );
}
