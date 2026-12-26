"use client";

import { useEffect, useState } from "react";

/**
 * Согласен ли читатель на движение.
 *
 * Два блока урока двигаются сами: в одном самолётик проплывает по команде, в
 * другом калька крутится по кругу. Обе анимации показывают смысл, а не
 * украшают, поэтому выключать их целиком нельзя — вместо этого при
 * `prefers-reduced-motion` результат показывается сразу и без промежуточных
 * кадров.
 *
 * Начальное значение — `true`: на сервере медиазапросов нет, а разметка обязана
 * совпасть с первой отрисовкой в браузере.
 */
export function useMotion(): boolean {
  const [allowed, setAllowed] = useState(true);

  useEffect(() => {
    // matchMedia есть не везде, где выполняется этот код: в jsdom его нет
    // вовсе. Отсутствие ответа означает согласие на движение.
    if (typeof window.matchMedia !== "function") return;
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const apply = () => setAllowed(!query.matches);
    apply();
    query.addEventListener("change", apply);
    return () => query.removeEventListener("change", apply);
  }, []);

  return allowed;
}
