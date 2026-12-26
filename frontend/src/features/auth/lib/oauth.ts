import type { getDictionary } from "@/shared/i18n/dictionary";

type Dictionary = ReturnType<typeof getDictionary>;

/**
 * Название сервиса на языке формы.
 *
 * Сервер называет провайдера по-русски — им же подписаны письма и кабинет, —
 * а кнопка на английской версии говорит «Yandex». Неизвестный словарю
 * провайдер остаётся с серверным названием: кнопка без подписи хуже.
 */
export function providerName(key: string, fallback: string, t: Dictionary): string {
  if (key === "yandex") return t.oauthYandex;
  if (key === "vk") return t.oauthVk;
  return fallback;
}

/**
 * Что сказать читателю, вернувшемуся от сервиса с отказом.
 *
 * В адресе приходит только наш код (`/auth?error=…`), и превращается он в
 * строку словаря, а не выводится как есть: адрес может прислать кто угодно,
 * и печатать его содержимое в форме входа нельзя.
 */
export function oauthErrorMessage(code: string, t: Dictionary): string {
  switch (code) {
    case "oauth_cancelled":
      return t.oauthCancelled;
    case "oauth_state_missing":
    case "oauth_state_mismatch":
    case "oauth_link_missing":
    case "oauth_signup_missing":
      return t.oauthExpired;
    case "oauth_unavailable":
    case "oauth_provider_error":
      return t.oauthUnavailable;
    case "oauth_email_taken":
      return t.oauthEmailTaken;
    default:
      return t.oauthFailed;
  }
}

/** Ключ провайдера из адреса: только то, что сервер вообще мог прислать. */
export const PROVIDER_KEY = /^[a-z]{2,32}$/;
