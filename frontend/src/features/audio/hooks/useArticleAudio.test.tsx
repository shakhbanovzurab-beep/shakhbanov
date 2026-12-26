import { act, cleanup, fireEvent, render, waitFor } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, describe, expect, it } from "vitest";

import type { PostAudio } from "@/shared/api/types";

import { stage, surface, unstage, type Stage } from "./audio-stage.samples";
import { useArticleAudio } from "./useArticleAudio";
import { type AudioActions, type AudioState, type NowPlaying } from "../lib/player";

/**
 * Движок аудиоверсии статьи: характеризационный набор перед разрезом.
 *
 * Журнал снимает после каждого шага то, что видно снаружи: состояние
 * панели, подсветку фразы, часы и ползунок, сохранённое место, отчёты о
 * прогрессе и экран блокировки. Разрез хука обязан оставить журнал прежним.
 */

const AUDIO: PostAudio = {
  url: "/audio/p-1.mp3",
  cues_url: "/audio/p-1.cues.json",
  duration_seconds: 4.5,
  voice: "alloy",
  segment_count: 3,
  size_bytes: 1024,
};
const PLAYING: NowPlaying = { title: "Статья", author: "Автор", site: "Сайт", cover: "/cover.png" };

/** Последние состояние и действия хука — их отдаёт обвязка после каждой отрисовки. */
const handle = {} as { state: AudioState; actions: AudioActions };

function report(state: AudioState, actions: AudioActions) {
  handle.state = state;
  handle.actions = actions;
}

function Harness() {
  const { state, actions, elementRef, clockRef, scrubberRef } = useArticleAudio("p-1", AUDIO, PLAYING);
  useEffect(() => report(state, actions), [state, actions]);
  return (
    <div>
      <audio ref={elementRef}>
        <track kind="captions" />
      </audio>
      <span ref={clockRef} />
      <input ref={scrubberRef} type="range" />
    </div>
  );
}

type Media = HTMLAudioElement & { _duration?: number; _ready?: number; _time?: number };

function media(): Media {
  return document.querySelector("audio") as Media;
}

function fire(name: string) {
  act(() => {
    media().dispatchEvent(new Event(name));
  });
}

async function frames() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 60));
  });
}

function look(record: Stage, step: string) {
  const track = document.querySelector("input");
  return {
    step,
    state: { ...handle.state },
    time: media()?._time ?? null,
    clock: document.querySelector("span:not([data-s])")?.textContent ?? null,
    track: track && { value: track.value, valuetext: track.getAttribute("aria-valuetext"), style: track.getAttribute("style") },
    ...surface(record),
  };
}

afterEach(() => {
  cleanup();
  unstage();
});

describe("движок аудиоверсии", () => {
  it("с начала статьи: место из хранилища, кадры, действия, экран блокировки и уход", async () => {
    window.localStorage.setItem("aud1:p-1", JSON.stringify({ segment: 1, ms: 1600, at: Date.now() }));
    const record = stage(false);
    const view = render(<Harness />);
    const journal = [look(record, "смонтирован")];

    await frames();
    media()._duration = 4.5;
    media()._ready = 1;
    fire("loadedmetadata");
    journal.push(look(record, "метаданные"));

    fire("playing");
    await frames();
    media()._time = 3.2;
    await frames();
    journal.push(look(record, "звучит, третья фраза"));

    act(() => handle.actions.cycleRate());
    act(() => handle.actions.setVolume(0));
    act(() => handle.actions.toggleMuted());
    act(() => handle.actions.nudge(30));
    act(() => handle.actions.stepSegment(-1));
    journal.push(look(record, "скорость, громкость, перемотка"));

    fireEvent.wheel(window);
    journal.push(look(record, "колесо снимает слежение"));
    act(() => handle.actions.setFollow(true));
    fireEvent.click(document.querySelector('[data-s="0"]') as Element);
    act(() => handle.actions.beginScrub());
    media()._time = 2;
    await frames();
    act(() => handle.actions.endScrub());
    act(() => handle.actions.toggle());
    journal.push(look(record, "щелчок по фразе, перетаскивание, пауза"));

    act(() => record.handlers.get("seekforward")?.({}));
    act(() => record.handlers.get("previoustrack")?.({}));
    act(() => record.handlers.get("seekto")?.({ seekTime: 1 }));
    journal.push(look(record, "кнопки экрана блокировки"));

    fire("ended");
    journal.push(look(record, "дослушано"));
    view.unmount();
    const unmounted = { step: "размонтирован", ...surface(record) };

    await waitFor(() => expect(record.beacons.length).toBeGreaterThan(0));
    await frames();
    expect({ journal: [...journal, unmounted], beacons: record.beacons }).toMatchSnapshot();
  });

  it("с прокрученной статьи: ждёт меток, встаёт на видимую фразу, помнит скорость", async () => {
    window.localStorage.setItem("aud1:rate", "1.5");
    const record = stage(true);
    render(<Harness />);
    const journal = [look(record, "смонтирован")];
    await frames();
    journal.push(look(record, "метки пришли"));
    media()._duration = 4.5;
    media()._ready = 1;
    fire("loadedmetadata");
    fire("waiting");
    journal.push(look(record, "метаданные и ожидание"));
    expect(journal).toMatchSnapshot();
  });

  it("показывает отказ воспроизведения и повторяет по нажатию", async () => {
    const record = stage(false);
    record.playFails.value = true;
    render(<Harness />);
    await frames();
    const journal = [look(record, "отказ")];
    act(() => handle.actions.toggle());
    journal.push(look(record, "повтор, ещё грузится"));
    await frames();
    journal.push(look(record, "снова отказ"));
    fire("error");
    expect(journal).toMatchSnapshot();
  });
});
