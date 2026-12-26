"use client";

import { useEffect, useRef } from "react";

/**
 * Морда Leo: скруглённый квадрат с двумя глазами.
 *
 * Зрачки следуют за курсором. Позиция пишется прямо в стиль узла, а не в
 * состояние: движение мыши приходит десятками событий в секунду, и
 * перерисовывать на каждое всё дерево панели незачем.
 */
export function LeoFace({
  size,
  eyeHeight,
  radius,
  gap,
}: {
  size: number;
  eyeHeight: number;
  radius: string;
  gap: number;
}) {
  const faceRef = useRef<HTMLSpanElement>(null);
  const eyesRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const onMove = (event: MouseEvent) => {
      const face = faceRef.current;
      const eyes = eyesRef.current;
      if (!face || !eyes) return;
      const rect = face.getBoundingClientRect();
      const dx = event.clientX - (rect.left + rect.width / 2);
      const dy = event.clientY - (rect.top + rect.height / 2);
      const distance = Math.hypot(dx, dy) || 1;
      const scale = Math.min(1, distance / 260);
      const x = ((dx / distance) * 3.2 * scale).toFixed(2);
      const y = ((dy / distance) * 2.6 * scale).toFixed(2);
      eyes.style.transform = `translate(${x}px, ${y}px)`;
    };

    window.addEventListener("mousemove", onMove, { passive: true });
    return () => window.removeEventListener("mousemove", onMove);
  }, []);

  return (
    <span
      ref={faceRef}
      data-leo-face
      aria-hidden
      className="leo-face grid flex-none place-items-center bg-[var(--color-accent)]"
      style={{ width: size, height: size, borderRadius: radius }}
    >
      <span ref={eyesRef} className="leo-eyes flex" style={{ gap }}>
        <span
          className="block w-1 rounded-full bg-white transition-[height] duration-[250ms]"
          style={{ height: eyeHeight }}
        />
        <span
          className="block w-1 rounded-full bg-white transition-[height] duration-[250ms]"
          style={{ height: eyeHeight }}
        />
      </span>
    </span>
  );
}
