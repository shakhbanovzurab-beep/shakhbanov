import "server-only";

import { apiFetch } from "@/shared/api/client";
import type { AuthorProfile, OAuthProvider, User } from "@/shared/api/account-types";

/** Профиль текущего читателя; null для гостя. */
export async function fetchCurrentUser(): Promise<User | null> {
  try {
    return await apiFetch<User>("/me", { withUser: true });
  } catch {
    return null;
  }
}

/** Публичный профиль автора. */
export function fetchAuthor(slug: string): Promise<AuthorProfile> {
  return apiFetch<AuthorProfile>(`/authors/${slug}`, { revalidate: 300, tags: ["authors"] });
}

/**
 * Способы входа через сторонние сервисы.
 *
 * Пусто, пока у сервера нет учётных данных провайдеров: кнопка, ведущая в
 * отказ, хуже отсутствующей. Отказ самого запроса — тоже пусто: окно входа
 * по почте работает и без этого списка.
 */
export async function fetchSignInProviders(): Promise<OAuthProvider[]> {
  try {
    return await apiFetch<OAuthProvider[]>("/auth/oauth", { revalidate: 300, tags: ["oauth"] });
  } catch {
    return [];
  }
}
