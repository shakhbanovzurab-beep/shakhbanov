/** Политика конфиденциальности: документ целиком. */

import type { LegalDocument } from "./model";
import { SITE, UPDATED } from "./operator";
import { PRIVACY_PROCESSING } from "./privacy-processing";
import { PRIVACY_SAFEGUARDS } from "./privacy-safeguards";
import { PRIVACY_SHARING } from "./privacy-sharing";

export const PRIVACY: LegalDocument = {
  slug: "privacy",
  title: "Политика конфиденциальности",
  lead:
    `Какие персональные данные собирает сайт ${SITE}, зачем, на каком ` +
    "основании, кому они передаются и как их удалить.",
  updated: UPDATED,
  sections: [
    ...PRIVACY_PROCESSING,
    ...PRIVACY_SHARING,
    ...PRIVACY_SAFEGUARDS,
  ],
};
