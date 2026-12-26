/**
 * Длина текста так, как её считает бэкенд.
 *
 * Счётчик под редактором обязан совпадать с сервером до знака: иначе читатель
 * видит «1998 из 2000», жмёт «Отправить» и получает отказ. Поэтому здесь
 * повторены те же правила, что в `app/shared/usertext.py`, — нормализация
 * NFKC, вырезание невидимых символов и потолок на комбинирующие метки.
 *
 * Это удобство, а не защита: настоящая проверка всё равно на сервере, потому
 * что до клиента дотянуться может кто угодно.
 */

/** Не больше двух комбинирующих меток на знак — как на бэкенде. */
const MAX_MARKS_PER_CHARACTER = 2;

// Невидимое и управляющее: форматирующие символы нулевой ширины, метки
// направления письма, суррогаты и частная область. Перевод строки и табуляция
// разрешены отдельно, до этой проверки.
const INVISIBLE = /[\p{Cf}\p{Cc}\p{Cs}\p{Co}]/u;
const COMBINING_MARK = /\p{M}/u;

/** Приводит текст к тому виду, в котором его сохранит и проверит сервер. */
export function normalizeUserText(raw: string): string {
  const unified = raw.replace(/\r\n?/g, "\n").normalize("NFKC");

  let result = "";
  let marks = 0;
  // Перебор по кодовым точкам, а не по единицам UTF-16: эмодзи занимает две
  // единицы, и посимвольный цикл разрезал бы его пополам.
  for (const char of unified) {
    if (COMBINING_MARK.test(char)) {
      marks += 1;
      if (marks > MAX_MARKS_PER_CHARACTER) continue;
    } else {
      marks = 0;
      if (char !== "\n" && char !== "\t" && INVISIBLE.test(char)) continue;
    }
    result += char;
  }

  return result
    .replace(/[^\S\n]{2,}/g, " ")
    .replace(/[^\S\n]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

/** Длина в видимых знаках: комбинирующая метка своего места не занимает. */
export function visibleLength(text: string): number {
  let length = 0;
  for (const char of text) {
    if (!COMBINING_MARK.test(char)) length += 1;
  }
  return length;
}

/** Сколько знаков реально займёт присланный текст после нормализации. */
export function countComment(raw: string): number {
  return visibleLength(normalizeUserText(raw));
}
