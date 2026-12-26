/** Урок «Понятие вектора»: форма заданий и двуязычная строка. */

import type { Locale } from "@/shared/api/types";

/** Двуязычная строка: локаль урока приходит виджету параметром. */
export type Text = { readonly ru: string; readonly en: string };

export const say = (text: Text, locale: Locale): string => (locale === "en" ? text.en : text.ru);

// --- Форма заданий --------------------------------------------------------

export type Option = {
  readonly id: string;
  readonly label: Text;
  readonly correct: boolean;
  /** Разбор именно этого варианта: чем он верен или какую подмену прячет. */
  readonly why: Text;
};

/** Кусок заметки Лёвы. Ровно один в наборе — враньё, его и ищут щелчком. */
export type Claim = { readonly text: Text; readonly bad: boolean; readonly why: Text };

/** Поле числового ответа: подпись и единственное верное значение. */
export type Slot = { readonly label: Text; readonly value: number };

type Common = {
  readonly id: string;
  readonly prompt: Text;
  /** Подсказка второго уровня: показывается только после повторной ошибки. */
  readonly hint: Text;
  /** Что читатель уносит с собой, когда задание решено. */
  readonly recap: Text;
};

export type Item = Common &
  (
    | { readonly kind: "choice"; readonly options: readonly Option[] }
    | { readonly kind: "multi"; readonly options: readonly Option[] }
    | { readonly kind: "number"; readonly slots: readonly Slot[]; readonly miss: Text }
    | { readonly kind: "spot"; readonly claims: readonly Claim[] }
  );

export type Block = {
  readonly id: string;
  readonly title: Text;
  readonly items: readonly Item[];
  /** Запасное задание: подкидывается после ошибки — «ещё один такой же». */
  readonly spare?: Item;
};
