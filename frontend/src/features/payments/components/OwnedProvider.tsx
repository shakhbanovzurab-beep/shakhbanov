"use client";

import { createContext, use, useEffect, useState } from "react";

import { useViewer } from "@/features/auth/hooks/useViewer";
import { fetchOwned } from "@/features/payments/api/client";

/**
 * Что из показанных товаров читатель уже купил.
 *
 * Состояние персональное, а страница статьи общая и кэшируемая, поэтому
 * оно догружается в браузере — одним запросом на весь блок, а не по
 * запросу на каждую кнопку. Кнопки читают его из контекста.
 */
type Owned = { ready: boolean; ids: ReadonlySet<string> };

const NOTHING: ReadonlySet<string> = new Set();
const PENDING: Owned = { ready: false, ids: NOTHING };
const NONE: Owned = { ready: true, ids: NOTHING };
const OwnedContext = createContext<Owned>(PENDING);

export function OwnedProvider({ ids, children }: { ids: string[]; children: React.ReactNode }) {
  const { user, loading } = useViewer();
  const [fetched, setFetched] = useState<{ request: string; ids: ReadonlySet<string> } | null>(null);
  const userId = user?.id ?? null;
  const productKey = ids.join(",");
  // Запрос нужен только вошедшему читателю; ключ меняется вместе с ним.
  const request = userId && productKey ? `${userId}|${productKey}` : null;

  useEffect(() => {
    if (!request) return;
    const controller = new AbortController();
    fetchOwned(productKey.split(","), controller.signal)
      .then((body) => setFetched({ request, ids: new Set(body.product_ids) }))
      .catch(() => {
        if (!controller.signal.aborted) setFetched({ request, ids: NOTHING });
      });
    return () => controller.abort();
  }, [request, productKey]);

  // Состояние выводится при отрисовке: гостю и пустому блоку ждать нечего.
  let owned = PENDING;
  if (!loading && !request) owned = NONE;
  else if (fetched && fetched.request === request) owned = { ready: true, ids: fetched.ids };

  return <OwnedContext value={owned}>{children}</OwnedContext>;
}

export function useOwned(): Owned {
  return use(OwnedContext);
}
