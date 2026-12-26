"use client";

import { useSyncExternalStore } from "react";

import type { User } from "@/shared/api/account-types";

/**
 * Профиль вошедшего читателя, запрошенный из браузера.
 *
 * Раньше пользователь приходил с сервера — и этим ломал кэш всего сайта.
 * `cookies()` в серверном компоненте переводит маршрут в динамический рендер,
 * а вызов стоял в макете `(site)`, то есть накрывал каждую страницу: статьи,
 * разделы и главная отдавались с `Cache-Control: no-store`, объявленный
 * `revalidate` не действовал, и ни CDN, ни bfcache не могли ничего сохранить.
 *
 * Персональная часть страницы — аватар в шапке со счётчиком, форма
 * комментария, кнопка «сохранить» — не нужна ни поисковику, ни читателю в
 * первом кадре. Поэтому она догружается после гидратации, а HTML остаётся
 * общим для всех и кэшируемым.
 *
 * Профиль — внешнее для React состояние, одно на страницу, и подписка на него
 * устроена как подписка, а не как эффект в каждом компоненте. Хук зовут
 * трое — бейдж в шапке, кнопка «сохранить» и блок взаимодействий под
 * статьёй, — и без общего хранилища страница статьи делала бы три
 * одинаковых запроса к `/me` на каждой загрузке.
 *
 * Гость — не ошибка, а нормальное состояние: любая неудача запроса означает
 * «читатель не вошёл», и страница остаётся рабочей.
 */

/** Состояние запроса: до ответа неизвестно, вошёл читатель или нет. */
export type Viewer = { user: User | null; loading: boolean };

/** Снимок для сервера и первого кадра: он же достаётся поисковику. */
const GUEST: Viewer = { user: null, loading: true };

let snapshot: Viewer = GUEST;
let loading: Promise<void> | null = null;
const listeners = new Set<() => void>();

function publish(next: Viewer): void {
  snapshot = next;
  for (const listener of listeners) listener();
}

/** Запрашивает профиль один раз на страницу. */
function ensureLoaded(): void {
  loading ??= fetch("/api/v1/me", { credentials: "same-origin" })
    .then((response) => (response.ok ? (response.json() as Promise<User>) : null))
    .catch(() => null)
    .then((user) => publish({ user, loading: false }));
}

function subscribe(onChange: () => void): () => void {
  listeners.add(onChange);
  ensureLoaded();
  return () => {
    listeners.delete(onChange);
  };
}

/**
 * Забывает профиль и запрашивает его заново.
 *
 * Нужен после выхода и после удаления аккаунта: иначе вкладка, оставшаяся
 * открытой, показывала бы в шапке аватар вышедшего читателя до перезагрузки
 * документа.
 */
export function forgetViewer(): void {
  loading = null;
  publish(GUEST);
  if (listeners.size > 0) ensureLoaded();
}

export function useViewer(): Viewer {
  return useSyncExternalStore(
    subscribe,
    () => snapshot,
    () => GUEST,
  );
}
