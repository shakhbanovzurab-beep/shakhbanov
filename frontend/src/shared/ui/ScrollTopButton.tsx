"use client";

import { useEffect, useState } from "react";

/** Доля прокрутки, после которой кнопка появляется. */
const SHOW_AFTER = 0.05;

/**
 * Кнопка возврата к началу статьи.
 *
 * Стоит слева, а не справа: правый нижний угол занимает Leo, и раскрытая
 * панель перекрыла бы кнопку. Появление — только opacity и transform.
 */
export function ScrollTopButton({ label }: { label: string }) {
  const [isVisible, setVisible] = useState(false);

  useEffect(() => {
    let frame = 0;

    const onScroll = () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const scrollable = document.documentElement.scrollHeight - window.innerHeight;
        setVisible(scrollable > 0 && window.scrollY / scrollable > SHOW_AFTER);
      });
    };

    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (frame) cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <button
      type="button"
      onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
      aria-label={label}
      title={label}
      hidden={!isVisible}
      className="scroll-top fixed bottom-6 left-6 z-[94] grid size-11 place-items-center rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] shadow-[var(--shadow-md)] transition-[opacity,transform] duration-300 ease-[cubic-bezier(.2,.7,.3,1)] hover:-translate-y-0.5"
      style={{
        opacity: isVisible ? 1 : 0,
        transform: isVisible ? undefined : "translateY(8px)",
      }}
    >
      <svg
        aria-hidden
        width="17"
        height="17"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M12 19V5" />
        <path d="M6 11l6-6 6 6" />
      </svg>
    </button>
  );
}
