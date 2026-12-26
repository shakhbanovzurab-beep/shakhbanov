"use client";

import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type RefObject } from "react";

import type { Completion, Suggestion } from "../../lib/complete";

/**
 * Подсказка редактора: её состояние, место и клавиши.
 *
 * Вынесена из редактора не ради размера файла, а потому что это отдельная
 * забота: редактор занят текстом и кареткой, подсказка — своим списком,
 * измерением шрифта и перехватом стрелок. Пока они жили вместе, в одном
 * компоненте соседствовали две несвязанные машины состояний.
 *
 * Вставку делает не хук, а редактор: замена куска текста с возвратом каретки
 * — это его работа, и второй такой же здесь быть не должно.
 */

/**
 * Запасные метрики шрифта, пока настоящие не измерены.
 *
 * Нужны на первую отрисовку: список обязан появиться на своём месте сразу, а
 * не прыгнуть туда после измерения.
 */
const METRICS = { lineHeight: 21, charWidth: 8.4 };

/** Сколько знаков в невидимой мерке: по ней считается ширина символа. */
const RULER_WIDTH = 10;

export type Suggesting = {
  hint: Completion | null;
  active: number;
  metrics: { lineHeight: number; charWidth: number };
  /** Ссылка на невидимую мерку шрифта. Её рисует редактор. */
  ruler: RefObject<HTMLSpanElement | null>;
  /** Пересчитывает подсказку под кареткой. */
  refresh: (text: string, cursor: number) => void;
  /** Набор символа снимает ручное закрытие: читатель продолжил печатать. */
  reopen: () => void;
  close: () => void;
  /** Строка и колонка каретки — по ним ставится список. */
  caretAt: (cursor: number) => { line: number; column: number };
  /** Клавиши списка. Возвращает `true`, если нажатие уже обработано. */
  handleKey: (event: KeyboardEvent<HTMLTextAreaElement>) => boolean;
};

export function useSuggestions(
  value: string,
  accept: (item: Suggestion, hint: Completion) => void,
  complete?: (code: string, cursor: number) => Completion | null,
  readOnly = false,
): Suggesting {
  const [hint, setHint] = useState<Completion | null>(null);
  const [active, setActive] = useState(0);
  const [metrics, setMetrics] = useState(METRICS);
  const ruler = useRef<HTMLSpanElement>(null);
  const dismissed = useRef(false);

  // Метрики шрифта снимаются один раз с невидимой мерки. Считать их
  // умозрительно нельзя: шрифт задан темой и меняется вместе с ней.
  useEffect(() => {
    const box = ruler.current?.getBoundingClientRect();
    if (box === undefined || box.width === 0) return;
    setMetrics({ lineHeight: box.height, charWidth: box.width / RULER_WIDTH });
  }, []);

  const refresh = useCallback(
    (text: string, cursor: number) => {
      if (complete === undefined || readOnly || dismissed.current) {
        setHint(null);
        return;
      }
      setHint(complete(text, cursor));
      setActive(0);
    },
    [complete, readOnly],
  );

  const caretAt = useCallback(
    (cursor: number) => {
      const before = value.slice(0, cursor);
      return {
        line: before.split("\n").length - 1,
        column: cursor - (before.lastIndexOf("\n") + 1),
      };
    },
    [value],
  );

  const handleKey = useCallback(
    (event: KeyboardEvent<HTMLTextAreaElement>) => {
      if (hint === null || hint.items.length === 0) return false;

      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const step = event.key === "ArrowDown" ? 1 : -1;
        setActive((current) => (current + step + hint.items.length) % hint.items.length);
        return true;
      }
      if (event.key === "Enter" || event.key === "Tab") {
        event.preventDefault();
        setHint(null);
        accept(hint.items[active], hint);
        return true;
      }
      if (event.key === "Escape") {
        event.preventDefault();
        // Закрытое вручную не открывается снова само: список, всплывающий
        // после каждого Escape, невозможно прогнать.
        dismissed.current = true;
        setHint(null);
        return true;
      }
      return false;
    },
    [accept, active, hint],
  );

  return {
    hint,
    active,
    metrics,
    ruler,
    refresh,
    reopen: useCallback(() => {
      dismissed.current = false;
    }, []),
    close: useCallback(() => setHint(null), []),
    caretAt,
    handleKey,
  };
}
