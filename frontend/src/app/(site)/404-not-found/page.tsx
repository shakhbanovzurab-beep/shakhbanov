import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { getDictionary } from "@/shared/i18n/dictionary";
import { resolveLocale } from "@/shared/lib/locale";

/**
 * Служебная страница для middleware.
 *
 * Прямой `/admin` переписывается сюда, чтобы отдать честный 404: секретный
 * путь не должен выдавать себя тем, что обычный адрес отвечает иначе.
 */

/**
 * Отрисовка по запросу: страница отвечает через общий макет раздела, а тот
 * читает из заголовков язык и одноразовое число политики содержимого.
 * Собранная заранее, она отвечала бы 500 вместо 404.
 */
export const dynamic = "force-dynamic";

/**
 * Метаданные до читателя не доезжают — страница всегда обрывается на 404, —
 * но объявлены явно: маршрут без них выглядит забытым, а `noindex` здесь
 * говорит ровно то, что есть.
 */
export async function generateMetadata(): Promise<Metadata> {
  const t = getDictionary(await resolveLocale());
  return { title: t.notFound, robots: { index: false, follow: false } };
}

export default function AdminHiddenPage() {
  notFound();
}
