import DOMPurify from "dompurify";

/**
 * Набор тегов, которые может породить серверный парсер комментариев.
 * Всё остальное вырезается: список закрытый, а не «запрещаем известное плохое».
 */
const ALLOWED_TAGS = [
  "p", "br", "strong", "em", "s", "code", "pre", "a",
  "blockquote", "ul", "ol", "li", "h1", "h2", "h3", "h4",
];
const ALLOWED_ATTR = ["href", "rel", "target", "class"];

/**
 * Очищает HTML пользовательского происхождения.
 *
 * Бэкенд уже экранирует сырой ввод, но это вторая независимая линия защиты:
 * регрессия в серверном парсере не должна превращаться в XSS у читателя.
 * Правила здесь одни на всех — и для показа комментария, и для загрузки его
 * же текста в редактор при правке.
 */
export function sanitizeUserHtml(html: string): string {
  return DOMPurify.sanitize(html, { ALLOWED_TAGS, ALLOWED_ATTR, ALLOW_DATA_ATTR: false });
}
