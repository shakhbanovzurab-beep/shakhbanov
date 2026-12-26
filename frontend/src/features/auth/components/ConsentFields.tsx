"use client";

import { ConsentCheckbox, ConsentText } from "@/features/auth/components/ConsentCheckbox";
import { legalTarget } from "@/features/legal/lib/model";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

type ConsentFieldsProps = {
  locale: Locale;
  accepted: boolean;
  onAccepted: (checked: boolean) => void;
  marketing: boolean;
  onMarketing: (checked: boolean) => void;
  /** Отступ блока в форме, где он стоит. */
  className?: string;
};

/**
 * Две галочки согласий: обработка данных — обязательно, рассылка — по желанию.
 *
 * Одни и те же для формы почты и для нового читателя, вошедшего через
 * Яндекс или VK ID. Два набора галочек однажды разошлись бы текстом или
 * ссылкой на документ, а согласие, данное под другим текстом, — уже другое
 * согласие. Закон не даёт собирать оба одной галочкой.
 */
export function ConsentFields({
  locale,
  accepted,
  onAccepted,
  marketing,
  onMarketing,
  className = "",
}: ConsentFieldsProps) {
  const t = getDictionary(locale);
  const consentLink = { ...legalTarget("consent", locale), label: t.authConsentLink };

  return (
    <div className={`${className} flex flex-col gap-2.5`.trim()}>
      <ConsentCheckbox name="accepted_terms" checked={accepted} onChange={onAccepted} required>
        <ConsentText template={t.authConsent} links={{ consent: consentLink }} />
      </ConsentCheckbox>
      <ConsentCheckbox name="marketing_consent" checked={marketing} onChange={onMarketing}>
        <ConsentText
          template={t.consentMarketing}
          links={{ consent: { ...legalTarget("newsletter", locale), label: t.legalConsentShort } }}
        />
      </ConsentCheckbox>
    </div>
  );
}
