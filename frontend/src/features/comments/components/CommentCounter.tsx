"use client";

import { useEffect, useState, type RefObject } from "react";

import { countComment } from "@/shared/lib/userText";

import { toMarkdown } from "../lib/markdown";
import { MAX_COMMENT_CHARS } from "../useCommentSubmit";

/**
 * Высота поля, выше которой комментарий считается объёмным.
 *
 * Одна строка — 16px кегль при межстрочном 1.55 плюс отступы. Пока текст
 * умещается в строку, до предела в две тысячи далеко, и считать нечего.
 */
const MULTILINE_HEIGHT = 46;

/** Доля предела, после которой остаток называется числом. */
const NEAR_LIMIT = 0.9;

const RADIUS = 8;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

type CommentCounterProps = {
  fieldRef: RefObject<HTMLDivElement | null>;
  /** Растёт на каждое изменение поля — по нему счётчик и пересчитывается. */
  revision: number;
  /** Шаблон подписи для читалки экрана: «Осталось {n} символов». */
  label: string;
};

/**
 * Остаток длины комментария — кольцом в ряду со скрепкой и кнопкой.
 *
 * Числом «294 / 2000» счётчик висел над кнопкой и требовал чтения там, где
 * читать нечего: пока до предела далеко, точная цифра не нужна, а нужен
 * ответ «много ли осталось». Кольцо отвечает на него формой, без чтения, и
 * стоит в одном ряду с остальными действиями, а не в пустоте справа.
 *
 * Число появляется в последней десятой части, когда остаток начинает решать,
 * влезет ли мысль. На пределе кольцо замкнуто и окрашено акцентом — тем же,
 * которым поле отказывается принимать следующий символ.
 *
 * Считает по Markdown, а не по видимому тексту: на сервер уходит именно он, и
 * лимит стоит на нём, поэтому полужирное начертание стоит четырёх символов.
 * Правила подсчёта те же, что на бэкенде: невидимые символы и комбинирующие
 * метки места не занимают.
 */
export function CommentCounter({ fieldRef, revision, label }: CommentCounterProps) {
  const [state, setState] = useState({ count: 0, isTall: false });

  useEffect(() => {
    const field = fieldRef.current;
    if (!field) return;
    setState({
      count: countComment(toMarkdown(field)),
      isTall: field.getBoundingClientRect().height > MULTILINE_HEIGHT,
    });
  }, [fieldRef, revision]);

  const { count, isTall } = state;
  const share = count / MAX_COMMENT_CHARS;
  const isNear = share >= NEAR_LIMIT;
  // Близость к пределу показываем всегда: это причина, по которой поле
  // перестанет принимать текст, и узнать о ней стоит заранее.
  if (!isNear && (!isTall || count === 0)) return null;

  const left = MAX_COMMENT_CHARS - count;
  const tone = isNear ? "var(--color-accent)" : "var(--color-text)";

  return (
    <span aria-live="polite" className="mr-1.5 flex items-center gap-1.5">
      <span className="sr-only">{label.replace("{n}", String(left))}</span>
      {isNear ? (
        <span
          aria-hidden
          className="font-mono text-[12px] tabular-nums"
          style={{ color: tone }}
        >
          {left}
        </span>
      ) : null}
      <svg aria-hidden width="18" height="18" viewBox="0 0 18 18" className="-rotate-90">
        <circle
          cx="9"
          cy="9"
          r={RADIUS}
          fill="none"
          stroke="var(--color-divider)"
          strokeWidth="2"
        />
        <circle
          cx="9"
          cy="9"
          r={RADIUS}
          fill="none"
          stroke={tone}
          strokeWidth="2"
          strokeLinecap="round"
          strokeDasharray={CIRCUMFERENCE}
          strokeDashoffset={CIRCUMFERENCE * (1 - Math.min(1, share))}
          opacity={isNear ? 1 : 0.4}
        />
      </svg>
    </span>
  );
}
