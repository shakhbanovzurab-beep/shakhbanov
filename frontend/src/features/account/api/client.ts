"use client";

import { api } from "@/shared/api/browser";
import type { CursorPage } from "@/shared/api/types";
import type { OAuthLink, OAuthProvider, OAuthStart, PendingEmailChange, SessionInfo, User, UserSettings } from "@/shared/api/account-types";
import type { FavoriteItem, MyComment, Note, NotificationItem, UnreadCount } from "@/shared/api/activity-types";

/**
 * Единственное место, где кабинет обращается к API.
 *
 * Не «так удобнее», а так проверяемо: адреса и формы запросов перестают
 * расползаться по десятку компонентов, и когда эндпоинт меняется, меняется
 * один файл. Ошибки наружу не глотаются — их показывает вызывающий, у
 * которого есть, куда их показать.
 */

// --- Профиль ---

export const saveProfile = (patch: Partial<{
  display_name: string;
  bio: string | null;
  /** Ссылки на площадки. Пустая строка снимает ссылку: сервер её отбрасывает. */
  links: Record<string, string>;
  locale: string;
  theme: string;
  if_unmodified_since: string;
}>) => api<User>("/me", { method: "PATCH", body: patch });

export function uploadAvatar(file: Blob, name: string): Promise<User> {
  const form = new FormData();
  form.append("file", file, name);
  return api<User>("/me/avatar", { method: "PUT", form });
}

export const deleteAvatar = () => api<User>("/me/avatar", { method: "DELETE" });

export const saveSettings = (patch: Partial<UserSettings>) =>
  api<UserSettings>("/me/settings", { method: "PATCH", body: patch });

// --- Почта ---

/**
 * Смена почты начинается с кода на текущий адрес.
 *
 * Пароль формой больше не спрашивается: вход идёт по коду из письма, и
 * подтверждение критического действия — тем же кодом у любого аккаунта.
 */
export const startEmailChange = (newEmail: string, code: string) =>
  api<PendingEmailChange>("/me/email", {
    method: "POST",
    body: { new_email: newEmail, code },
  });

/** Код подтверждения критического действия на текущий адрес аккаунта. */
export const requestConfirmCode = (purpose: "delete_account" | "change_email") =>
  api<{ status: string }>("/me/confirm-code", { method: "POST", body: { purpose } });

export const resendEmailCode = () =>
  api<PendingEmailChange>("/me/email/resend", { method: "POST" });

export const confirmEmailChange = (code: string) =>
  api<User>("/me/email/confirm", { method: "POST", body: { code } });

export const cancelEmailChange = () => api<void>("/me/email", { method: "DELETE" });

// --- Удаление аккаунта ---

/** `code` не передаётся, когда читатель входит через сервис: хватает почты. */
export const deleteAccount = (payload: { confirmation: string; code?: string }) =>
  api<void>("/me", { method: "DELETE", body: payload });

// --- Безопасность ---

export const fetchSessions = (signal?: AbortSignal) =>
  api<SessionInfo[]>("/auth/sessions", { signal });

export const revokeSession = (id: string) =>
  api<unknown>(`/auth/sessions/${id}`, { method: "DELETE" });

export const revokeOtherSessions = () =>
  api<unknown>("/auth/sessions/revoke-others", { method: "POST" });

export const logout = () => api<void>("/auth/logout", { method: "POST", body: {} });

// --- Вход через сторонние сервисы ---

export const fetchOAuthProviders = (signal?: AbortSignal) =>
  api<OAuthProvider[]>("/auth/oauth", { signal });

export const fetchOAuthLinks = (signal?: AbortSignal) =>
  api<OAuthLink[]>("/auth/oauth/linked", { signal });

/**
 * Начинает поход к сервису. `next` — куда вернуть читателя после входа:
 * сервер примет только путь на этом сайте.
 */
export const startOAuth = (provider: string, next?: string) =>
  api<OAuthStart>(
    `/auth/oauth/${provider}/start${next ? `?${new URLSearchParams({ next })}` : ""}`,
    { method: "POST" },
  );

export const unlinkOAuth = (provider: string) =>
  api<void>(`/auth/oauth/${provider}`, { method: "DELETE" });

// --- Уведомления ---

export function fetchNotifications(
  params: { cursor?: string | null; unread?: boolean },
  signal?: AbortSignal,
) {
  const query = new URLSearchParams();
  if (params.cursor) query.set("cursor", params.cursor);
  if (params.unread) query.set("unread", "true");
  return api<CursorPage<NotificationItem>>(`/notifications/?${query}`, { signal });
}

export const markNotificationsRead = (ids: string[]) =>
  api<UnreadCount>("/notifications/read", { method: "POST", body: { ids } });

export const markAllRead = () => api<UnreadCount>("/notifications/read-all", { method: "POST" });

export const removeNotifications = (ids: string[]) =>
  api<UnreadCount>("/notifications/remove", { method: "POST", body: { ids } });

export const clearReadNotifications = () =>
  api<void>("/notifications/read", { method: "DELETE" });

// --- Комментарии ---

export function fetchMyComments(
  params: { cursor?: string | null; status?: string | null },
  signal?: AbortSignal,
) {
  const query = new URLSearchParams();
  if (params.cursor) query.set("cursor", params.cursor);
  if (params.status) query.set("status", params.status);
  return api<CursorPage<MyComment>>(`/me/comments?${query}`, { signal });
}

export const updateComment = (id: string, bodyMd: string) =>
  api<unknown>(`/comments/${id}`, { method: "PATCH", body: { body_md: bodyMd } });

export const deleteComment = (id: string) =>
  api<void>(`/comments/${id}`, { method: "DELETE" });

// --- Заметки ---

export function fetchNotes(
  params: { cursor?: string | null; q?: string },
  signal?: AbortSignal,
) {
  const query = new URLSearchParams();
  if (params.cursor) query.set("cursor", params.cursor);
  if (params.q) query.set("q", params.q);
  return api<CursorPage<Note>>(`/notes/?${query}`, { signal });
}

export const updateNote = (id: string, comment: string | null) =>
  api<Note>(`/notes/${id}`, { method: "PATCH", body: { comment } });

export const deleteNotes = (ids: string[]) =>
  api<{ removed: number }>("/notes/delete", { method: "POST", body: { ids } });

// --- Избранное ---

export function fetchFavorites(cursor?: string | null, signal?: AbortSignal) {
  const query = new URLSearchParams();
  if (cursor) query.set("cursor", cursor);
  return api<CursorPage<FavoriteItem>>(`/favorites/?${query}`, { signal });
}

export const removeFavorites = (ids: string[]) =>
  api<{ removed: number; total: number }>("/favorites/remove", {
    method: "POST",
    body: { ids },
  });
