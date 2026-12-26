"use client";

import { useEffect, useRef } from "react";

/**
 * Полоса прогресса чтения — 3px акцентного цвета в самом верху страницы.
 *
 * Прокрутка стреляет десятки раз в секунду, поэтому ширина меняется через ref
 * напрямую в DOM: перерисовывать React-дерево на каждый кадр значило бы ронять
 * частоту кадров на длинных статьях.
 */
export function ReadingProgressBar() {
  const barRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let frame = 0;

    const update = () => {
      frame = 0;
      const root = document.documentElement;
      const max = root.scrollHeight - root.clientHeight;
      const ratio = max > 0 ? Math.min(1, root.scrollTop / max) : 0;
      if (barRef.current) barRef.current.style.width = `${(ratio * 100).toFixed(2)}%`;
    };

    const onScroll = () => {
      if (frame === 0) frame = requestAnimationFrame(update);
    };

    window.addEventListener("scroll", onScroll, { passive: true });
    update();
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (frame) cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <div aria-hidden className="fixed inset-x-0 top-0 z-[60] h-[3px] bg-transparent">
      <div ref={barRef} className="h-full w-0 bg-[var(--color-accent)] transition-[width] duration-150 ease-linear" />
    </div>
  );
}
