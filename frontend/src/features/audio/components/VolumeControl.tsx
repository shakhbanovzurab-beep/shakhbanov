"use client";

import type { AudioActions, AudioState } from "../lib/player";

import { VolumeIcon } from "./icons";
import { ROUND } from "./player-classes";

/** Кнопка звука и ползунок громкости — только на широком экране. */
export function VolumeControl({
  state,
  actions,
  labels,
}: {
  readonly state: AudioState;
  readonly actions: AudioActions;
  readonly labels: { readonly mute: string; readonly unmute: string; readonly volume: string };
}) {
  return (
    <span className="ml-1 hidden items-center gap-1.5 min-[560px]:flex">
      <button
        type="button"
        className={ROUND}
        aria-label={state.muted ? labels.unmute : labels.mute}
        title={state.muted ? labels.unmute : labels.mute}
        onClick={actions.toggleMuted}
      >
        <VolumeIcon className="size-[21px]" muted={state.muted} />
      </button>
      <input
        type="range"
        className="aud-track h-6 w-[76px]"
        min={0}
        max={1}
        step={0.05}
        value={state.muted ? 0 : state.volume}
        aria-label={labels.volume}
        style={{ ["--played" as string]: `${(state.muted ? 0 : state.volume) * 100}%` }}
        onChange={(event) => actions.setVolume(Number(event.target.value))}
      />
    </span>
  );
}
