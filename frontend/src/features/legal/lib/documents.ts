/**
 * Юридические документы сайта.
 *
 * Тексты лежат кодом, а не в базе: они меняются раз в год, зато нужны на
 * форме регистрации при каждом заходе, и лишний запрос к API здесь ни к чему.
 * Версии на английском нет намеренно — документы составлены по российскому
 * праву, и переводить их без юриста значит выдавать пересказ за оригинал.
 *
 * Политика описывает то, что сайт делает на самом деле: проверку Cloudflare
 * Turnstile, письма через SMTP, файлы в объектном хранилище, помощника Leo,
 * поиск и модерацию поверх OpenRouter и рекомендации по истории чтения.
 * Что обязательно и почему — docs/legal/README.md. Документ, перечисляющий
 * обработку «вообще», не защищает никого: субъект не узнаёт из него ничего
 * полезного, а оператор не может подтвердить ни одного своего утверждения.
 */

import { CONSENT } from "./consent";
import { COOKIES } from "./cookies";
import type { LegalDocument, LegalSlug } from "./model";
import { NEWSLETTER } from "./newsletter";
import { OFFER } from "./offer";
import { PRIVACY } from "./privacy";
import { PUBLICATION } from "./publication";
import { RECOMMENDATIONS } from "./recommendations";

const DOCUMENTS: Record<LegalSlug, LegalDocument> = {
  privacy: PRIVACY,
  consent: CONSENT,
  newsletter: NEWSLETTER,
  publication: PUBLICATION,
  cookies: COOKIES,
  recommendations: RECOMMENDATIONS,
  offer: OFFER,
};

/** Документ по адресу страницы; null — такого документа нет. */
export function getLegalDocument(slug: string): LegalDocument | null {
  return slug in DOCUMENTS ? DOCUMENTS[slug as LegalSlug] : null;
}

