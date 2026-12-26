"use client";

import { clockText, type AudioActions, type AudioHandle } from "../lib/player";

/**
 * Полоса перемотки с часами по краям.
 *
 * Положение и прошедшее время пишет движок напрямую по ссылкам, мимо React:
 * здесь только начальные значения и обработчики перетаскивания.
 */
export function PlayerScrubber({
  actions,
  clockRef,
  scrubberRef,
  durationSeconds,
  label,
}: {
  readonly actions: AudioActions;
  readonly clockRef: AudioHandle["clockRef"];
  readonly scrubberRef: AudioHandle["scrubberRef"];
  readonly durationSeconds: number;
  readonly label: string;
}) {
  return (
    <div className="flex items-center gap-3">
      <span
        ref={clockRef}
        className="w-[42px] shrink-0 text-right text-[12px] tabular-nums opacity-70"
      >
        {clockText(0)}
      </span>
      <input
        ref={scrubberRef}
        type="range"
        className="aud-track h-6 min-w-0 flex-1"
        min={0}
        max={Math.max(1, Math.round(durationSeconds))}
        step={1}
        defaultValue={0}
        aria-label={label}
        aria-valuetext={clockText(0)}
        onPointerDown={actions.beginScrub}
        onPointerUp={actions.endScrub}
        onKeyUp={actions.endScrub}
        onChange={(event) => actions.seekTo(Number(event.target.value))}
      />
      <span className="w-[42px] shrink-0 text-[12px] tabular-nums opacity-55">
        {clockText(durationSeconds)}
      </span>
    </div>
  );
}
