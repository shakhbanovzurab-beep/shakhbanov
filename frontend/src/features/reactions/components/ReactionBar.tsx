"use client";

import { useRouter } from "next/navigation";
import {
  useCallback,
  useEffect,
  useMemo,
  useOptimistic,
  useRef,
  useState,
  useTransition,
} from "react";

import { EmojiPicker } from "@/features/reactions/components/EmojiPicker";
import { order } from "@/features/reactions/lib/emoji";

type ReactionsState = { counts: Record<string, number>; mine: string[] };

type ReactionBarProps = {
  postId: string;
  initial: ReactionsState;
  labels: { title: string; pick: string; add: string };
  isAuthenticated: boolean;
  /** Вход с возвратом сюда же — в языковой версии читателя. */
  loginHref: string;
};

/**
 * Панель эмодзи-реакций.
 *
 * Реакций у читателя столько, сколько он захочет, но каждый смайл — по разу:
 * нажатие ставит свою реакцию или снимает её, не трогая соседние. Раньше
 * реакция была одна на статью, и «огонь» подменял «сердце».
 *
 * Отклик оптимистичный: реакция — жест, и ждать сеть здесь нельзя. Нажатая
 * реакция проигрывает pop, поэтому её ключ держится в состоянии до конца
 * анимации.
 */
export function ReactionBar({
  postId,
  initial,
  labels,
  isAuthenticated,
  loginHref,
}: ReactionBarProps) {
  const router = useRouter();
  const [serverState, setServerState] = useState(initial);
  const [, startTransition] = useTransition();
  const [isPickerOpen, setPickerOpen] = useState(false);
  const [bumped, setBumped] = useState<string | null>(null);
  const row = useRef<HTMLDivElement>(null);

  const [state, applyOptimistic] = useOptimistic(
    serverState,
    (current: ReactionsState, emoji: string): ReactionsState => {
      const isMine = current.mine.includes(emoji);
      const counts = { ...current.counts };
      const next = (counts[emoji] ?? 0) + (isMine ? -1 : 1);
      // Ключ с нулём убирается, иначе снятая последняя реакция осталась бы
      // висеть фишкой без счётчика.
      if (next > 0) counts[emoji] = next;
      else delete counts[emoji];
      return {
        counts,
        mine: isMine
          ? current.mine.filter((item) => item !== emoji)
          : [...current.mine, emoji],
      };
    },
  );

  // Палитра закрывается по щелчку мимо и по Escape: она перекрывает текст
  // статьи, и уводить её должно тем же движением, что открыло.
  useEffect(() => {
    if (!isPickerOpen) return;

    const away = (event: PointerEvent) => {
      if (!row.current?.contains(event.target as Node)) setPickerOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setPickerOpen(false);
    };

    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", away);
      document.removeEventListener("keydown", escape);
    };
  }, [isPickerOpen]);

  const toggle = useCallback(
    (emoji: string) => {
      if (!isAuthenticated) {
        // Гостю реакции недоступны: уводим на вход и возвращаем обратно.
        router.push(loginHref);
        return;
      }
      setPickerOpen(false);
      setBumped(emoji);
      setTimeout(() => setBumped(null), 400);
      startTransition(async () => {
        applyOptimistic(emoji);
        const response = await fetch(`/api/v1/posts/${postId}/reactions`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ emoji }),
        });
        if (response.ok) {
          const data = (await response.json()) as {
            counts: Record<string, number>;
            my_reactions: string[];
          };
          setServerState({ counts: data.counts, mine: data.my_reactions });
        }
      });
    },
    [applyOptimistic, isAuthenticated, loginHref, postId, router],
  );

  const chips = useMemo(() => order(state.counts), [state.counts]);
  const mine = useMemo(() => new Set(state.mine), [state.mine]);

  return (
    <section
      aria-label={labels.title}
      className="mt-14 rounded-[28px] bg-[var(--color-surface)] p-7"
    >
      <p className="mb-4 text-[11px] tracking-[0.18em] uppercase opacity-64">
        {labels.title}
      </p>

      <div ref={row} className="relative flex flex-wrap items-center gap-2">
        {chips.map((emoji) => {
          const count = state.counts[emoji] ?? 0;
          const isMine = mine.has(emoji);
          return (
            <button
              key={emoji}
              type="button"
              onClick={() => toggle(emoji)}
              aria-pressed={isMine}
              aria-label={emoji}
              className="flex h-9 items-center gap-1.5 rounded-full border px-3.5 text-[17px] leading-none transition-[transform,background,border-color] duration-[220ms] ease-[cubic-bezier(.2,.7,.3,1)] hover:-translate-y-[2px]"
              style={{
                borderColor: isMine
                  ? "var(--color-accent)"
                  : "var(--color-divider)",
                background: isMine ? "var(--color-accent-200)" : "transparent",
                color: isMine ? "var(--color-accent-900)" : undefined,
                animation:
                  bumped === emoji
                    ? "pop .4s cubic-bezier(.2,.7,.3,1)"
                    : undefined,
              }}
            >
              <span aria-hidden>{emoji}</span>
              {/* Ноль не пишется: пустое табло из нулей выглядит так, будто
                  статью не читали, хотя её просто ещё не отметили. */}
              {count > 0 ? (
                <span
                  aria-hidden
                  className="text-[13.5px] font-bold tabular-nums"
                  style={{ opacity: isMine ? 1 : 0.7 }}
                >
                  {count}
                </span>
              ) : null}
            </button>
          );
        })}

        <button
          type="button"
          onClick={() => setPickerOpen((open) => !open)}
          aria-expanded={isPickerOpen}
          aria-label={labels.add}
          title={labels.add}
          className="grid size-9 place-items-center rounded-full border border-[var(--color-divider)] transition-[background,border-color,transform] duration-200 hover:-translate-y-[2px] hover:border-[var(--color-accent)] hover:bg-[var(--color-accent-200)]"
          style={{
            background: isPickerOpen
              ? "var(--color-accent-200)"
              : "transparent",
            borderColor: isPickerOpen ? "var(--color-accent)" : undefined,
          }}
        >
          <svg
            aria-hidden
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
            className="transition-transform duration-200"
            style={{ transform: isPickerOpen ? "rotate(45deg)" : undefined }}
          >
            <path d="M12 6v12M6 12h12" />
          </svg>
        </button>

        {isPickerOpen ? (
          // Раскрывается вверх и от левого края ряда, а не от самой кнопки:
          // с добавленными смайлами «плюс» уезжает вправо, и привязанная к
          // нему панель вылезала бы за край экрана.
          <EmojiPicker label={labels.pick} mine={mine} toggle={toggle} />
        ) : null}
      </div>
    </section>
  );
}
