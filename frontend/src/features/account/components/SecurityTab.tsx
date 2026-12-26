"use client";

import { useCallback, useEffect, useState } from "react";

import {
  fetchOAuthLinks,
  fetchOAuthProviders,
  fetchSessions,
  revokeOtherSessions,
  revokeSession,
} from "@/features/account/api/client";
import { LinkedServices } from "@/features/account/components/LinkedServices";
import { SessionList } from "@/features/account/components/SessionList";
import { errorMessage, isAborted } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import type { OAuthLink, OAuthProvider, SessionInfo, User } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { useToast } from "@/shared/ui/Toaster";

/** Всё, что нужно вкладке за один заход. */
type Snapshot = {
  sessions: SessionInfo[];
  providers: OAuthProvider[];
  links: OAuthLink[];
};

/**
 * Подключённые сервисы и список провайдеров.
 *
 * Отказ здесь не должен ронять всю вкладку: сессии важнее, а вход
 * через сторонние сервисы может быть просто не настроен.
 */
async function loadServices(
  signal: AbortSignal,
): Promise<{ providers: OAuthProvider[]; links: OAuthLink[] }> {
  const [providers, links] = await Promise.all([
    fetchOAuthProviders(signal).catch(() => [] as OAuthProvider[]),
    fetchOAuthLinks(signal).catch(() => [] as OAuthLink[]),
  ]);
  return { providers, links };
}

/**
 * Безопасность аккаунта: способ входа, сервисы и активные сессии.
 *
 * Смены пароля и настройки второго фактора здесь нет намеренно: вход идёт
 * только по коду из письма, и поле пароля, которым больше нигде не входят,
 * лишь путало бы. Сам второй шаг входа сервер сохраняет — его просит форма
 * входа, если у аккаунта он когда-то был включён.
 *
 * Раздел показывал заглушку «готовится», хотя всё, что ему нужно, уже
 * хранилось: таблица `refresh_tokens` знает и устройство, и адрес, и время
 * каждой сессии. Завершить чужую сессию было нельзя ничем, кроме «выйти
 * везде», а этой кнопки в интерфейсе тоже не было.
 *
 * Завершение сессии — не косметика. Отзыв refresh-токена сам по себе не
 * выгоняет устройство сразу: его access-токен живёт ещё четверть часа.
 * Поэтому сервер вместе с отзывом увеличивает версию сессий и тут же выдаёт
 * текущей вкладке новую пару — чужое устройство теряет доступ немедленно,
 * своё не замечает ничего. Именно поэтому после завершения список
 * перезапрашивается: идентификаторы сессий изменились.
 */
export function SecurityTab({ user, locale }: { user: User; locale: Locale }) {
  const t = getDictionary(locale);
  const notify = useToast();
  // Список помечен отпечатком запроса: «загружается» — это «ответ ещё не
  // пришёл на текущий отпечаток», а не отдельное состояние, выставляемое
  // синхронно внутри эффекта. Так снимается и лишний каскад отрисовок, и
  // гонка, в которой ответ на устаревший запрос подменяет свежий.
  const [loaded, setLoaded] = useState<{ stamp: number; rows: Snapshot } | null>(null);
  const [failure, setFailure] = useState<{ stamp: number; message: string } | null>(null);
  const [reloads, setReloads] = useState(0);
  const [isBusy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    // Независимые запросы идут вместе: последовательные await сложили бы
    // свои задержки, а зависимости между ними нет.
    Promise.all([fetchSessions(controller.signal), loadServices(controller.signal)])
      .then(([sessions, services]) =>
        setLoaded({ stamp: reloads, rows: { sessions, ...services } }),
      )
      .catch((caught: unknown) => {
        if (isAborted(caught)) return;
        setFailure({ stamp: reloads, message: errorMessage(caught, t.loadFailed) });
      });
    return () => controller.abort();
  }, [reloads, t.loadFailed]);

  const fresh = loaded?.stamp === reloads ? loaded.rows : null;
  const failed = failure?.stamp === reloads ? failure.message : null;
  const state = fresh ? "ready" : failed ? "error" : "loading";
  const sessions = fresh?.sessions ?? [];
  const error = failed;
  const reload = useCallback(() => setReloads((value) => value + 1), []);

  const endSession = useCallback(
    async (id: string) => {
      setBusy(true);
      try {
        await revokeSession(id);
        notify(t.secSessionEnded);
        setReloads((value) => value + 1);
      } catch (caught) {
        notify(errorMessage(caught, t.actionFailed), "error");
      } finally {
        setBusy(false);
      }
    },
    [notify, t.actionFailed, t.secSessionEnded],
  );

  const endOthers = useCallback(async () => {
    setBusy(true);
    try {
      await revokeOtherSessions();
      notify(t.secOthersEnded);
      setReloads((value) => value + 1);
    } catch (caught) {
      notify(errorMessage(caught, t.actionFailed), "error");
    } finally {
      setBusy(false);
    }
  }, [notify, t.actionFailed, t.secOthersEnded]);

  return (
    <>
      <h2 className="m-0 mb-1.5 text-[26px] tracking-[-0.03em]">{t.security}</h2>
      <p className="mb-7 max-w-[62ch] text-[14px] opacity-70">{t.securityLead}</p>

      <section className="mb-8">
        <h3 className="m-0 mb-1 text-[12px] font-bold tracking-[0.12em] uppercase opacity-55">
          {t.secSignIn}
        </h3>
        <div className="border-t border-[var(--color-divider)] py-4">
          <p className="m-0 text-[15px]">{t.secSignInCode}</p>
          <p className="m-0 mt-1 text-[13px] opacity-64">{user.email}</p>
        </div>
      </section>

      {fresh ? (
        <LinkedServices
          locale={locale}
          providers={fresh.providers}
          links={fresh.links}
          onChange={reload}
        />
      ) : null}

      <SessionList
        locale={locale}
        state={state}
        sessions={sessions}
        error={error}
        isBusy={isBusy}
        onEndSession={endSession}
        onEndOthers={endOthers}
        onRetry={reload}
      />
    </>
  );
}
