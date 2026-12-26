"use client";

import type { LeoTurn } from "@/features/leo/lib/leo-state";
import { useCopied } from "@/features/leo/lib/use-copied";

type TurnLabels = { copy: string; copied: string; edit: string; retry: string };

/** Текст реплики целиком — то, что кладётся в буфер по «Скопировать». */
function turnText(turn: LeoTurn): string {
  const parts: string[] = [];
  for (const block of turn.blocks) {
    if (block.type === "text") parts.push(block.text);
    else if (block.type === "code") parts.push(block.code);
    else if (block.type === "math") parts.push(block.latex);
  }
  return parts.join("\n\n");
}

/**
 * Действия над репликой.
 *
 * У вопроса читателя — копирование и правка, у ответа Leo — копирование и
 * «переспросить». Иконка повтора вращается, пока идёт новый запрос.
 */
export function TurnActions({
  turn,
  isUser,
  isRetrying,
  labels,
  onEdit,
  onRetry,
}: {
  turn: LeoTurn;
  isUser: boolean;
  isRetrying: boolean;
  labels: TurnLabels;
  onEdit: () => void;
  onRetry: () => void;
}) {
  const { copied, copy } = useCopied();

  return (
    <div className={`-mt-0.5 flex gap-0.5 ${isUser ? "self-end" : ""}`}>
      {/* Скопированное подтверждается галочкой: подпись рядом с кнопкой
          заняла бы место, которого под репликой нет, а одной яркости иконки
          читатель не замечает. Подпись при этом меняется тоже — галочку
          скринридер не видит. */}
      <ActionButton
        label={copied ? labels.copied : labels.copy}
        onClick={() => copy(turnText(turn))}
        active={copied}
        done={copied}
      >
        {copied ? (
          <path d="M5 12.5l4.5 4.5L19 7.5" />
        ) : (
          <>
            <rect x="8.5" y="8.5" width="11.5" height="11.5" rx="3.4" />
            <path d="M15.5 5.2A2.6 2.6 0 0 0 13.4 4H7.4A3.4 3.4 0 0 0 4 7.4v6a2.6 2.6 0 0 0 1.2 2.1" />
          </>
        )}
      </ActionButton>

      {isUser ? (
        <ActionButton label={labels.edit} onClick={onEdit}>
          <path d="M4 20h4L19 9a2.5 2.5 0 0 0-3.5-3.5L4.5 16.5 4 20z" />
          <path d="M14.5 6.5l3.5 3.5" />
        </ActionButton>
      ) : (
        <ActionButton label={labels.retry} onClick={onRetry} spinning={isRetrying}>
          {/* Та же круговая стрелка, что у рестарта ядра в лаборатории:
              одно действие — начать заново — рисуется одним знаком. Хвост
              входит в дугу, поэтому знак остаётся целым и на пятнадцати
              точках, и в повороте, пока идёт новый запрос. */}
          <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8" />
          <path d="M21 3v5h-5" />
        </ActionButton>
      )}
    </div>
  );
}

/** Иконка-кнопка 26×26, приглушённая до наведения. */
function ActionButton({
  label,
  onClick,
  active,
  done,
  spinning,
  children,
}: {
  label: string;
  onClick: () => void;
  active?: boolean;
  /** Готово: знак красится шалфейным, как галочки выполненных шагов. */
  done?: boolean;
  spinning?: boolean;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="grid size-[26px] place-items-center rounded-lg transition-[opacity,background] hover:bg-[var(--color-surface)] hover:opacity-100"
      style={{
        opacity: active || spinning ? 1 : 0.4,
        color: done ? "var(--color-accent-2-700)" : undefined,
      }}
    >
      <svg
        aria-hidden
        width="15"
        height="15"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
        className={spinning ? "animate-[spin_0.9s_linear_infinite]" : undefined}
      >
        {children}
      </svg>
    </button>
  );
}
