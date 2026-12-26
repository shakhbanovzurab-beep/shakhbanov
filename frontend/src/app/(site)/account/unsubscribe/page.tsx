import type { Metadata } from "next";

import { UnsubscribeExchange } from "@/features/account/components/UnsubscribeExchange";
import { getDictionary } from "@/shared/i18n/dictionary";
import { resolveLocale } from "@/shared/lib/locale";

/** Страница отписки персональна и служебна: индексировать её нечего. */
export async function generateMetadata(): Promise<Metadata> {
  const t = getDictionary(await resolveLocale());
  return { title: t.unsubTitle, robots: { index: false, follow: false } };
}

/**
 * Отписка от дайджеста по ссылке из письма.
 *
 * Токен живёт во фрагменте адреса, а не в строке запроса. Фрагмент не уходит
 * на сервер вовсе: его нет ни в журнале прокси, ни в заголовке Referer,
 * который браузер отправляет сторонним ресурсам страницы. По той же причине
 * там же живёт токен ссылки входа.
 *
 * Входа страница не требует: ссылка подписана, действует на один аккаунт и
 * выключает ровно одну настройку. Требовать вход здесь значило бы сделать
 * «отписаться» длиннее, чем «пожаловаться на спам», — а второе выключает
 * заодно и письма подтверждения адреса.
 */
export default async function UnsubscribePage() {
  const locale = await resolveLocale();
  const t = getDictionary(locale);

  return (
    <main className="mx-auto flex min-h-[52vh] max-w-[560px] flex-col justify-center px-6 py-20 text-center">
      <h1 className="m-0 mb-3 text-[34px] tracking-[-0.03em]">{t.unsubTitle}</h1>
      <UnsubscribeExchange locale={locale} />
    </main>
  );
}
