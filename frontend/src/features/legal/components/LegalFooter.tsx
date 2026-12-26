import type { Locale } from "@/shared/api/types";
import { getDictionary, type Dictionary } from "@/shared/i18n/dictionary";

import type { LegalSlug } from "../lib/model";
import { INN, OGRNIP } from "../lib/operator";
import { ConsentSettingsButton } from "./ConsentSettingsButton";
import { LegalLink } from "./LegalLink";

/**
 * Приглушённый текст нижнего яруса. Цвет, а не `opacity` на всём блоке:
 * иначе ссылке нечем стать ярче при наведении — прозрачность родителя
 * ребёнок не перебивает. 64% от цвета текста держат контраст выше 4,5:1 в
 * обеих темах.
 */
const MUTED = "text-[color-mix(in_srgb,var(--color-text)_64%,transparent)]";
const LINK =
  "underline-offset-[3px] transition-colors hover:text-[var(--color-text)] hover:underline focus-visible:text-[var(--color-text)]";
const HEADING = "m-0 mb-3 text-[11px] font-bold tracking-[0.16em] uppercase";

type Column = { heading: string; items: { slug: LegalSlug; label: string }[] };

/**
 * Документы по колонкам — по тому, зачем читатель их ищет: что происходит с
 * данными, на что он соглашался, на каких условиях работает сайт. Порядок
 * колонок и состав — здесь; адреса и тексты — в `lib/`.
 */
function columns(t: Dictionary): Column[] {
  return [
    {
      heading: t.footerData,
      items: [
        { slug: "cookies", label: t.legalCookies },
        { slug: "privacy", label: t.legalPrivacy },
        { slug: "recommendations", label: t.legalRecommendations },
      ],
    },
    {
      heading: t.footerConsents,
      items: [
        { slug: "newsletter", label: t.footerConsentNewsletter },
        { slug: "consent", label: t.footerConsentProcessing },
        { slug: "publication", label: t.footerConsentPublication },
      ],
    },
    { heading: t.footerTerms, items: [{ slug: "offer", label: t.legalOffer }] },
  ];
}

/**
 * Нижний ярус подвала: документы колонками и оператор.
 *
 * Документы стоят здесь все: политика должна быть доступна со страниц, где
 * собираются данные (ч. 2 ст. 18.1 152-ФЗ), правила рекомендаций — со
 * страниц, где работает подбор (ст. 10.2-2 149-ФЗ), а согласия читатель
 * ищет внизу, а не в форме, которую уже отправил. Колонка оператора — те
 * сведения, по которым субъект опознаёт, кому писать, и рядом с ними отзыв
 * согласия на cookie.
 */
export function LegalFooter({ locale }: { locale: Locale }) {
  const t = getDictionary(locale);
  return (
    <div
      className={`mt-8 grid grid-cols-2 gap-x-6 gap-y-8 border-t border-[var(--color-divider)] pt-8 text-[13px] leading-[1.5] @min-[900px]/app:grid-cols-4 ${MUTED}`}
    >
      {columns(t).map((column) => (
        <nav key={column.heading} aria-label={column.heading}>
          <p className={HEADING}>{column.heading}</p>
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {column.items.map((item) => (
              <li key={item.slug}>
                <LegalLink slug={item.slug} locale={locale} className={LINK}>
                  {item.label}
                </LegalLink>
              </li>
            ))}
          </ul>
        </nav>
      ))}
      <div>
        <p className={HEADING}>{t.footerOperator}</p>
        <p className="m-0 mb-2">{t.operatorName}</p>
        {/* Номер не рвётся с подписью: «ОГРНИП» на одной строке, а цифры на
            другой читаются как два разных реквизита. */}
        <p className="m-0 mb-2 text-[12px] whitespace-nowrap tabular-nums">
          {t.operatorInn.replace("{inn}", INN)}
          <br />
          {t.operatorOgrnip.replace("{ogrnip}", OGRNIP)}
        </p>
        <ConsentSettingsButton label={t.consentSettings} className={`cursor-pointer text-left ${LINK}`} />
      </div>
    </div>
  );
}
