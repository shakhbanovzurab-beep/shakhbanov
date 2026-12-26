import { tokenCall, tokenPage, tokenPagePolicy } from "@/features/auth/lib/yandex-token-page";
import { SITE_URL } from "@/shared/lib/seo";

/**
 * Адрес возврата кнопки «Войти с Яндекс ID»: принимает токен и передаёт его
 * форме входа. Зарегистрирован в приложении Яндекса как Redirect URI.
 *
 * Служебный документ: не индексируется, не кэшируется, ссылок на него нет.
 */

export const dynamic = "force-static";

const CALL = tokenCall(new URL(SITE_URL).origin);

export function GET(): Response {
  return new Response(tokenPage(CALL), {
    headers: {
      "content-type": "text/html; charset=utf-8",
      "content-security-policy": tokenPagePolicy(CALL),
      "x-robots-tag": "noindex, nofollow",
      "referrer-policy": "no-referrer",
      // Страница — всплывающее окно, пришедшее с домена Яндекса: токен она
      // передаёт через `window.opener`, а строгий COOP обрывает эту связь.
      "cross-origin-opener-policy": "unsafe-none",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff",
    },
  });
}
