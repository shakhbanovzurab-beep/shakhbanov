/**
 * Проверка адреса возврата после входа.
 *
 * Проверка `startsWith("/")` отсекала `https://evil.example`, но пропускала
 * `//evil.example`: строка начинается со слэша, а браузер разбирает её как
 * протокол-относительный адрес и уходит на чужой origin. Тот же разбор у
 * `/\evil.example` — обратный слэш браузеры приводят к прямому.
 *
 * Открытый редирект на домене издателя — это не абстрактный риск: ссылку с
 * доверенным доменом используют в фишинге, а читателя выбрасывает на чужую
 * страницу ровно в тот момент, когда он только что ввёл учётные данные.
 *
 * Поэтому решение принимает не форма строки, а разбор адреса: значение
 * годится, только если после разрешения относительно своего origin оно на
 * этом же origin и осталось.
 */

/** Куда возвращать, если переданному адресу доверять нельзя. */
export const DEFAULT_NEXT = "/account";

/** База для разбора: конкретный хост не важен, важно совпадение origin. */
const BASE = "https://s.invalid";

/**
 * Возвращает безопасный внутренний путь.
 *
 * Принимает `/account`, `/blog/x?a=1#h`; отвергает `https://evil.example`,
 * `//evil.example`, `/\evil.example` и всё, что не разбирается.
 */
export function safeNext(raw: string | undefined | null): string {
  if (!raw || !raw.startsWith("/")) return DEFAULT_NEXT;
  // Обратный слэш во втором символе браузер трактует как второй слэш.
  if (raw.startsWith("//") || raw.startsWith("/\\")) return DEFAULT_NEXT;

  let resolved: URL;
  try {
    resolved = new URL(raw, BASE);
  } catch {
    return DEFAULT_NEXT;
  }
  if (resolved.origin !== BASE) return DEFAULT_NEXT;
  return `${resolved.pathname}${resolved.search}${resolved.hash}`;
}
