"use client";

import { useLeo } from "@/features/leo/components/LeoProvider";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

/**
 * Второй путь со страницы вопроса: спросить помощника, а не человека.
 *
 * Кнопка не дублирует форму, а разгружает её. Вопрос «в какой статье было
 * про X» не требует ни письма, ни ответа автора — на него Leo отвечает за
 * секунды, и почтовый ящик остаётся для того, ради чего он нужен.
 */
export function AskLeoButton({ locale }: { locale: Locale }) {
  const t = getDictionary(locale);
  const { actions } = useLeo();

  return (
    <button
      type="button"
      onClick={actions.open}
      className="lift rounded-full border border-[var(--color-divider)] px-7 py-3 text-[15px] font-bold"
    >
      {t.feedbackAskLeo}
    </button>
  );
}
