import type { ProfileLinkKey } from "@/shared/api/account-types";

/**
 * Площадки профиля: их порядок и названия.
 *
 * Отдельно от значка намеренно: это данные, а не разметка, и модуль со
 * значком остаётся модулем с одним компонентом. Порядок тот же, что и на
 * сервере, — форма профиля и страница читателя обязаны совпадать глазами.
 */

/** Названия площадок: не переводятся — это имена собственные. */
export const NETWORK_TITLES: Record<ProfileLinkKey, string> = {
  telegram: "Telegram",
  github: "GitHub",
  linkedin: "LinkedIn",
  x: "X",
};

/** Порядок полей и значков — один и тот же, что и на сервере. */
export const NETWORKS: readonly ProfileLinkKey[] = ["telegram", "github", "linkedin", "x"];
