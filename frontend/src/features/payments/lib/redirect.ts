import type { CheckoutOut } from "@/features/payments/types";

/**
 * Хосты страницы оплаты банка. Ссылка приходит от нашего же сервера, но
 * переход на неё — единственное место, где сайт отправляет читателя с
 * деньгами наружу, и чужой хост здесь означал бы ошибку, а не оплату.
 */
// `tbank-online.com` — не догадка: на этот хост указывает PaymentURL, который
// вернул DEMO-терминал 12.10.2026 (pay.tbank-online.com/…).
const BANK_HOSTS = ["tbank.ru", "tinkoff.ru", "tbank-online.com"];

export function isBankUrl(raw: string): boolean {
  try {
    const url = new URL(raw);
    return (
      url.protocol === "https:" &&
      BANK_HOSTS.some((host) => url.hostname === host || url.hostname.endsWith(`.${host}`))
    );
  } catch {
    return false;
  }
}

/**
 * Отправляет читателя на форму банка — или на страницу результата, если
 * платёж уже закрыт (повтор того же ключа после оплаты).
 *
 * Переход — присваиванием адреса, а не отправкой `<form>` к банку: политика
 * `form-action 'self'` такую форму не пропустит, а навигация документа ею
 * не ограничена.
 */
export function goToBank(out: CheckoutOut, push: (href: string) => void): void {
  if (out.payment_url && isBankUrl(out.payment_url)) {
    window.location.assign(out.payment_url);
    return;
  }
  push(`/pay/${out.payment_id}`);
}
