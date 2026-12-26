/** Словарь интерфейса. Строки перенесены из прототипа. */

import type { Locale } from "@/shared/api/types";

import * as account from "./sections/account";
import * as audio from "./sections/audio";
import * as auth from "./sections/auth";
import * as blog from "./sections/blog";
import * as comments from "./sections/comments";
import * as common from "./sections/common";
import * as feedback from "./sections/feedback";
import * as legal from "./sections/legal";
import * as leo from "./sections/leo";
import * as library from "./sections/library";
import * as navigation from "./sections/navigation";
import * as notifications from "./sections/notifications";
import * as payments from "./sections/payments";
import * as push from "./sections/push";
import * as security from "./sections/security";
import * as settings from "./sections/settings";

// Разделы живут своими файлами: у каждого русский объект задаёт ключи, а
// английский обязан повторить их ровно — пропуск или лишний ключ ловит
// проверка типов раздела, как прежде ловила аннотация `Dictionary`.
const ru = {
  ...navigation.ru,
  ...blog.ru,
  ...comments.ru,
  ...leo.ru,
  ...audio.ru,
  ...feedback.ru,
  ...legal.ru,
  ...auth.ru,
  ...security.ru,
  ...account.ru,
  ...settings.ru,
  ...notifications.ru,
  ...push.ru,
  ...payments.ru,
  ...library.ru,
  ...common.ru,
} as const;

/** Ключи фиксированы русским словарём, значения — обычные строки. */
type Dictionary = Record<keyof typeof ru, string>;

const en: Dictionary = {
  ...navigation.en,
  ...blog.en,
  ...comments.en,
  ...leo.en,
  ...audio.en,
  ...feedback.en,
  ...legal.en,
  ...auth.en,
  ...security.en,
  ...account.en,
  ...settings.en,
  ...notifications.en,
  ...push.en,
  ...payments.en,
  ...library.en,
  ...common.en,
};

const DICTIONARIES: Record<Locale, Dictionary> = { ru, en };

/** Возвращает словарь под язык читателя. */
export function getDictionary(locale: Locale): Dictionary {
  return DICTIONARIES[locale];
}

export type { Dictionary };
