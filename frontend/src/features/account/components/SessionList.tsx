"use client";

import type { Locale } from "@/shared/api/types";
import type { SessionInfo } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDateTime } from "@/shared/lib/format";
import { ErrorState, ListSkeleton } from "@/shared/ui/States";

/** Активные сессии аккаунта: своя помечена, чужие можно завершить по одной или все сразу. */
export function SessionList({
  locale,
  state,
  sessions,
  error,
  isBusy,
  onEndSession,
  onEndOthers,
  onRetry,
}: {
  locale: Locale;
  state: "loading" | "ready" | "error";
  sessions: SessionInfo[];
  error: string | null;
  isBusy: boolean;
  onEndSession: (id: string) => Promise<void>;
  onEndOthers: () => Promise<void>;
  onRetry: () => void;
}) {
  const t = getDictionary(locale);
  const others = sessions.filter((row) => !row.is_current).length;

  return (
    <section>
      <div className="mb-1 flex flex-wrap items-baseline gap-3">
        <h3 className="m-0 text-[12px] font-bold tracking-[0.12em] uppercase opacity-55">
          {t.secSessions}
        </h3>
        <span className="flex-1" />
        {others > 0 ? (
          <button
            type="button"
            onClick={onEndOthers}
            disabled={isBusy}
            className="lift rounded-full border border-[var(--color-divider)] px-4 py-2 text-[13px] font-bold hover:bg-[var(--color-bg)] disabled:opacity-60"
          >
            {t.secEndOthers}
          </button>
        ) : null}
      </div>
      <p className="mt-2 mb-3.5 max-w-[62ch] text-[13.5px] leading-[1.6] opacity-70">
        {t.secSessionsLead}
      </p>

      {state === "loading" ? <ListSkeleton rows={2} height={76} label={t.loading} /> : null}

      {state === "error" ? (
        <ErrorState
          message={error ?? t.loadFailed}
          retryLabel={t.retry}
          onRetry={onRetry}
        />
      ) : null}

      {state === "ready" ? (
        <ul className="flex flex-col">
          {sessions.map((row) => (
            <li
              key={row.id}
              className="flex flex-wrap items-center gap-3 border-t border-[var(--color-divider)] py-3.5"
            >
              <div className="min-w-0 flex-1">
                <p className="m-0 text-[15px] font-semibold">
                  {row.browser} · {row.os}
                  {row.is_current ? (
                    <span className="ml-2 rounded-full bg-[var(--color-bg)] px-2.5 py-0.5 text-[12px] font-bold text-[var(--color-accent-700)]">
                      {t.secCurrent}
                    </span>
                  ) : null}
                </p>
                <p className="m-0 mt-1 text-[13px] opacity-64">
                  {row.ip_hint ? `${row.ip_hint} · ` : ""}
                  {t.secLastSeen} {formatDateTime(row.last_seen_at, locale)}
                </p>
              </div>
              {row.is_current ? null : (
                <button
                  type="button"
                  onClick={() => void onEndSession(row.id)}
                  disabled={isBusy}
                  className="lift rounded-full border border-[var(--color-divider)] px-4 py-2 text-[13px] font-bold text-[var(--color-danger)] hover:bg-[var(--color-bg)] disabled:opacity-60"
                >
                  {t.secEndSession}
                </button>
              )}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
