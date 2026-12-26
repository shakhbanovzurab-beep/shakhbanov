"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

/** Ниже этого сдвига шапка не прячется: короткие рывки не должны её дёргать. */
const THRESHOLD = 8;
/** До этой позиции шапка видна всегда — иначе она мигала бы у самого верха. */
const TOP_ZONE = 120;

/**
 * Шапка, уезжающая вверх при прокрутке вниз.
 *
 * Направление считается от предыдущей позиции, а состояние обновляется только
 * при смене направления: писать в него на каждый кадр прокрутки — верный
 * способ уронить частоту кадров при чтении длинной статьи.
 */
export function StickyHeader({ children }: { children: ReactNode }) {
  const [isHidden, setHidden] = useState(false);
  const lastY = useRef(0);

  // Боковые колонки статьи прилипают под шапку и занимают её место, когда она
  // уехала. Флаг живёт на <html>: так его видит CSS, и колонкам не нужен
  // собственный подписчик на прокрутку.
  useEffect(() => {
    const root = document.documentElement;
    if (isHidden) root.dataset.headerHidden = "true";
    else delete root.dataset.headerHidden;
    return () => {
      delete root.dataset.headerHidden;
    };
  }, [isHidden]);

  useEffect(() => {
    lastY.current = window.scrollY;
    let frame = 0;

    const onScroll = () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const y = window.scrollY;
        const delta = y - lastY.current;
        if (Math.abs(delta) < THRESHOLD) return;
        lastY.current = y;
        setHidden(y > TOP_ZONE && delta > 0);
      });
    };

    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (frame) cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <div
      className="sticky top-0 z-50 transition-transform duration-300 ease-[cubic-bezier(.2,.7,.3,1)]"
      style={{ transform: isHidden ? "translateY(-100%)" : undefined }}
    >
      {children}
    </div>
  );
}
