"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { api } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath } from "@/shared/lib/locale-path";

type State = "working" | "done" | "failed";

/**
 * Обмен токена из фрагмента адреса на выключенный дайджест.
 *
 * Работает сразу, без кнопки «подтвердите отписку». Лишний шаг здесь стоит
 * дороже, чем кажется: читатель, которому не дали отписаться в одно нажатие,
 * нажимает «спам», и следом до него перестают доходить письма подтверждения
 * адреса и входа.
 *
 * Фрагмент стирается из адреса сразу после чтения: он остаётся в истории
 * браузера и в списке недавних вкладок, а действует ссылка год.
 */
export function UnsubscribeExchange({ locale }: { locale: Locale }) {
  const [state, setState] = useState<State>("working");
  const t = getDictionary(locale);

  useEffect(() => {
    const token = new URLSearchParams(window.location.hash.slice(1)).get("token");
    if (token) {
      window.history.replaceState(null, "", window.location.pathname);
    }
    // Отсутствие токена — тот же исход, что и отказ сервера: ссылка не
    // сработала. Ветка ведёт в тот же `.catch`, чтобы состояние не
    // выставлялось синхронно внутри эффекта.
    Promise.resolve(token)
      .then((value) => {
        if (!value) throw new Error("no token");
        return api<void>("/digest/unsubscribe", { method: "POST", body: { token: value } });
      })
      .then(() => setState("done"))
      .catch(() => setState("failed"));
  }, []);

  return (
    <>
      <p aria-live="polite" className="m-0 mb-7 text-[16px] leading-[1.6] opacity-75">
        {state === "working" ? t.unsubWorking : null}
        {state === "done" ? t.unsubDone : null}
        {state === "failed" ? t.unsubFailed : null}
      </p>
      <div className="flex flex-wrap justify-center gap-3">
        <Link
          href={localizedPath("/account?tab=settings", locale)}
          className="lift inline-flex rounded-full bg-[var(--color-accent)] px-6 py-[13px] text-[15px] font-bold text-[var(--color-on-accent)]"
        >
          {t.unsubSettings}
        </Link>
        <Link
          href={localizedPath("/", locale)}
          className="lift inline-flex rounded-full border border-[var(--color-divider)] px-6 py-[13px] text-[15px] font-bold"
        >
          {t.home}
        </Link>
      </div>
    </>
  );
}
