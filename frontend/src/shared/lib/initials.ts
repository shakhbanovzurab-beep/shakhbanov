/**
 * Инициалы из имени: две первые буквы первых двух слов.
 *
 * Используются везде, где у человека нет аватарки — в шапке, в редакторе
 * комментария, в ветке обсуждения и в карточке автора.
 */
export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}
