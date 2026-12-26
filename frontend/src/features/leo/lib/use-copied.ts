"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Сколько держится подтверждение. Столько же живёт галочка у блоков кода в
 * статьях: одно действие — один отклик, и разной длины у них быть не должно.
 */
const SHOWN_MS = 1600;

/**
 * Копирование с видимым подтверждением.
 *
 * Нажатие на иконку копирования ничего не меняет на экране: буфер обмена
 * невидим, и читатель не знает, сработало ли. Поэтому кнопка на полторы
 * секунды превращается в галочку — тот же отклик, что у блоков кода в
 * статьях.
 *
 * Отметка ставится после ответа буфера, а не до: браузер может отказать в
 * доступе, и галочка соврала бы. Таймер живёт в ссылке и перезапускается на
 * каждом нажатии — иначе второе подряд копирование гасило бы галочку по
 * первому сроку.
 */
export function useCopied(): { copied: boolean; copy: (text: string) => void } {
  const [copied, setCopied] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timer.current !== null) clearTimeout(timer.current);
    };
  }, []);

  const copy = useCallback((text: string) => {
    void navigator.clipboard
      ?.writeText(text)
      .then(() => {
        if (timer.current !== null) clearTimeout(timer.current);
        setCopied(true);
        timer.current = setTimeout(() => setCopied(false), SHOWN_MS);
      })
      .catch(() => {
        // В доступе отказано — подтверждать нечего.
      });
  }, []);

  return { copied, copy };
}
