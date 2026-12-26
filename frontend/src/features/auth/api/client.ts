"use client";

import { api } from "@/shared/api/browser";

/**
 * Запросы входа из браузера.
 *
 * Вход и регистрация — один путь: адрес почты, код из письма. Есть ли у
 * адреса аккаунт, форма не знает и узнать не может — сервер отвечает одинаково,
 * иначе ручка стала бы способом перебирать зарегистрированные адреса.
 *
 * Продление сессии здесь выключено: 401 у входа означает неверный код или
 * развилку второго фактора, а не истёкший токен.
 */

export type EmailStart = {
  email: string;
  /** Согласие обязательно для всех: форма не знает, вход это или регистрация. */
  accepted_terms: true;
  marketing_consent: boolean;
  /** Пустая строка — капча на стенде не настроена. */
  captcha_token: string;
};

/** Ответ на верный код: пара токенов уже в cookie, скрипту нужен только итог. */
export type CodeResult = {
  /** Код завершил регистрацию нового аккаунта, а не вход в существующий. */
  registered?: boolean;
};

export const startWithEmail = (payload: EmailStart) =>
  api<{ status: string }>("/auth/email", { method: "POST", body: payload, refresh: false });

export const consumeCode = (email: string, code: string) =>
  api<CodeResult>("/auth/code", { method: "POST", body: { email, code }, refresh: false });

/**
 * Код из письма, подтверждающий подключение сервиса к аккаунту с той же
 * почтой. Какой профиль подключается, браузер не сообщает — он лежит в
 * httpOnly-cookie, поставленной при возврате от сервиса.
 */
export const confirmOAuthLink = (code: string) =>
  api<CodeResult>("/auth/oauth/link/confirm", { method: "POST", body: { code }, refresh: false });

/**
 * Чем кончился вход через сервис: сессия открыта, новый читатель ставит
 * галочки согласий или почта ждёт кода из письма. Второй фактор приходит
 * отказом `mfa_required`, как у входа по коду.
 */
export type OAuthResult = {
  status: "signed_in" | "consent" | "link";
  provider: string;
  registered: boolean;
};

/** Код и устройство, которые отдал виджет VK ID One Tap. */
export type OAuthCodeGrant = { code: string; state: string; device_id: string | null };

export const oauthCode = (provider: string, grant: OAuthCodeGrant) =>
  api<OAuthResult>(`/auth/oauth/${provider}/code`, { method: "POST", body: grant, refresh: false });

export const oauthToken = (provider: string, accessToken: string) =>
  api<OAuthResult>(`/auth/oauth/${provider}/token`, {
    method: "POST",
    body: { access_token: accessToken },
    refresh: false,
  });

export const oauthSignup = (marketingConsent: boolean) =>
  api<OAuthResult>("/auth/oauth/signup", {
    method: "POST",
    body: { accepted_terms: true, marketing_consent: marketingConsent },
    refresh: false,
  });
