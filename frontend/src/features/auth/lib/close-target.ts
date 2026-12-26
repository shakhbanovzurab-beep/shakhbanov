import type { Locale } from "@/shared/api/types";
import { localizedPath } from "@/shared/lib/locale-path";

/**
 * Разделы, куда гостя не пускают: оттуда его самого и привели ко входу.
 *
 * Вернуть туда закрывшего окно значило бы отправить его по кругу: страница
 * снова перенаправит на вход.
 */
const PRIVATE = ["/account", "/favorites"];

/** Путь адреса без строки запроса, якоря и языкового префикса. */
function barePath(href: string): string {
  const path = href.split(/[?#]/, 1)[0];
  return localizedPath(path, "ru");
}

/**
 * Куда уводит закрытие окна входа, открытого прямой ссылкой.
 *
 * Под таким окном нет страницы, к которой можно вернуться шагом назад, —
 * поэтому закрытие ведёт туда, откуда читателя прислали (`next`), а если
 * это закрытый раздел — на главную его языка.
 */
export function closeTarget(next: string, locale: Locale): string {
  const path = barePath(next);
  const isPrivate = PRIVATE.some((prefix) => path === prefix || path.startsWith(`${prefix}/`));
  return isPrivate ? localizedPath("/", locale) : next;
}
