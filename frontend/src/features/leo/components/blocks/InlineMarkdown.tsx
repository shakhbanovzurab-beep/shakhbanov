import type { ReactNode } from "react";

import { keyed } from "@/features/leo/lib/keyed";
import { splitMath, type Segment } from "@/features/leo/lib/math";

import { Formula } from "./Formula";

/**
 * Строчный markdown в ответе Leo.
 *
 * Контракт разрешает в тексте только акценты, `инлайн-код` и ссылки —
 * заголовков в панели диалога нет. Разметка разбирается в элементы React,
 * а не в HTML-строку: текст приходит от языковой модели, и путь через
 * `dangerouslySetInnerHTML` означал бы XSS на любой удачной инъекции.
 *
 * Проходов два. Сначала из текста вынимаются формулы: внутри TeX `*` и `_` —
 * часть записи, и разбирать их как разметку нельзя. Разметка ищется уже в
 * том, что осталось прозой.
 *
 * Курсив на подчёркиваниях требует небуквенного окружения — правило
 * markdown, но здесь оно важнее обычного: в `\sum_{n=0}` и `x_i` подчёркивание
 * стоит внутри слова, и без этого условия пара таких индексов схлопывалась бы
 * в курсив, съедая часть формулы.
 *
 * Регулярное выражение вынесено из компонента: оно не зависит от пропсов и
 * пересоздавалось бы на каждый рендер.
 */
const TOKEN =
  /(\*\*[^*\n]+\*\*|__[^_\n]+__|~~[^~\n]+~~|`[^`\n]+`|\*[^*\n]+\*|(?<![\p{L}\p{N}])_[^_\n]+_(?![\p{L}\p{N}])|\[[^\]\n]+\]\([^)\s]+\))/gu;

const LINK = /^\[([^\]]+)\]\(([^)\s]+)\)$/;

/** Схемы, которым разрешено быть в href: `javascript:` сюда не проходит. */
function safeHref(href: string): string | null {
  if (href.startsWith("/") || href.startsWith("#")) return href;
  return /^https?:\/\//i.test(href) ? href : null;
}

/** Разбирает один токен в элемент; неизвестное остаётся текстом. */
function render(token: string, key: number): ReactNode {
  if (token.startsWith("**") || token.startsWith("__")) {
    return <strong key={key}>{token.slice(2, -2)}</strong>;
  }
  if (token.startsWith("~~")) {
    return (
      <s key={key} className="opacity-70">
        {token.slice(2, -2)}
      </s>
    );
  }
  if (token.startsWith("`")) {
    return (
      <code
        key={key}
        className="rounded-[5px] bg-[var(--color-bg)] px-[5px] py-px font-mono text-[0.92em]"
      >
        {token.slice(1, -1)}
      </code>
    );
  }

  const link = LINK.exec(token);
  if (link) {
    const href = safeHref(link[2]);
    return href ? (
      <a
        key={key}
        href={href}
        className="underline decoration-from-font underline-offset-2"
        rel="nofollow noopener"
      >
        {link[1]}
      </a>
    ) : (
      link[1]
    );
  }

  return <em key={key}>{token.slice(1, -1)}</em>;
}

/** Проза одного отрезка: акценты, инлайн-код и ссылки. */
function Markdown({ text }: { text: string }) {
  // split по группе захвата чередует обычный текст и токены разметки,
  // поэтому нечётные позиции — всегда разметка.
  const parts = text.split(TOKEN);
  return <>{parts.map((part, index) => (index % 2 === 1 ? render(part, index) : part))}</>;
}

/** Ключ отрезка: содержимое, а не позиция — текст пересобирается на каждый токен. */
function identity(segment: Segment): string {
  return segment.kind === "math" ? `math:${segment.latex}` : `text:${segment.text}`;
}

/** Строка текста с разобранными формулами и строчной разметкой. */
export function InlineMarkdown({ text }: { text: string }) {
  return (
    <>
      {keyed(splitMath(text), identity).map(({ key, item }) =>
        item.kind === "math" ? (
          <Formula key={key} latex={item.latex} display={item.display} />
        ) : (
          <Markdown key={key} text={item.text} />
        ),
      )}
    </>
  );
}

/**
 * Текст читателя.
 *
 * Вопрос выводится как есть: разметку в нём никто не расставлял, а звёздочки
 * и подчёркивания в живом тексте встречаются. Формулы — исключение: их
 * вставляют осознанно, любой привычной обёрткой, и показывать их сырым TeX
 * значило бы не ответить на очевидное ожидание.
 */
export function PlainMath({ text }: { text: string }) {
  return (
    <>
      {keyed(splitMath(text), identity).map(({ key, item }) =>
        item.kind === "math" ? (
          <Formula key={key} latex={item.latex} display={item.display} />
        ) : (
          <span key={key}>{item.text}</span>
        ),
      )}
    </>
  );
}
