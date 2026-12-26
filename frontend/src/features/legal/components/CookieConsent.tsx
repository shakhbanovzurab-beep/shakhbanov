"use client";

import type { Locale } from "@/shared/api/types";

import { ConsentBanner } from "./ConsentBanner";
import { ConsentSettings } from "./ConsentSettings";
import { TrackerScripts } from "./TrackerScripts";

/**
 * Всё, что сайт показывает о cookie, в одном месте: вопрос о согласии, окно
 * настроек и загрузчик сторонних счётчиков.
 *
 * Вопрос задаётся всегда, а не только при подключённой Метрике: собственная
 * статистика чтения и рекомендации для гостя — тоже обработка персональных
 * данных, и до ответа «да» события чтения не отправляются (`trackEvents`).
 */
export function CookieConsent({ locale }: { locale: Locale }) {
  return (
    <>
      <TrackerScripts />
      <ConsentBanner locale={locale} />
      <ConsentSettings locale={locale} />
    </>
  );
}
