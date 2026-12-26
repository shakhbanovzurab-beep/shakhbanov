import type { Locale, PostCorrection } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { formatDate } from "@/shared/lib/format";

/**
 * Опровержение над текстом статьи (N-02).
 *
 * Статья с ошибкой не удаляется: читатель, пришедший по старой ссылке, должен
 * узнать, что его ввели в заблуждение, и узнать раньше, чем прочтёт ошибку.
 * Поэтому блок стоит над текстом, а не в конце, и называет три вещи — когда,
 * что было неверно, что верно. Та же запись уходит в разметку как
 * `correction` (`article-schema.ts`).
 */
export function CorrectionNotice({
  correction,
  locale,
}: {
  correction: PostCorrection;
  locale: Locale;
}) {
  const t = getDictionary(locale);
  return (
    <aside
      aria-labelledby="correction-title"
      className="mb-10 rounded-[20px] border-l-4 border-[var(--color-danger)] bg-[color-mix(in_srgb,var(--color-danger)_9%,transparent)] px-6 py-5"
    >
      <p id="correction-title" className="m-0 font-semibold">
        {t.correctionTitle}{" "}
        <time dateTime={correction.on}>{formatDate(correction.on, locale)}</time>
      </p>
      <dl className="mt-3 mb-0 grid gap-2">
        <dt className="font-medium">{t.correctionWrong}</dt>
        <dd className="m-0">{correction.wrong}</dd>
        <dt className="font-medium">{t.correctionRight}</dt>
        <dd className="m-0">{correction.right}</dd>
      </dl>
    </aside>
  );
}
