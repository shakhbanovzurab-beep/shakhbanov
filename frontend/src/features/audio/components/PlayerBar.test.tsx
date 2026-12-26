import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { nextRate, RATES, type AudioActions, type AudioState } from "../lib/player";

import { PlayerBar, type PlayerLabels } from "./PlayerBar";

/**
 * Панель проигрывателя.
 *
 * Проверяется не вёрстка, а то, чем панель пользуются: доступные имена кнопок,
 * состояние play/pause и то, что действие уходит с правильным знаком. Ошибка
 * в знаке перемотки не падает и не видна в типах — она просто отправляет
 * слушателя не туда.
 */

// Уборка не автоматическая: `globals` в конфигурации не включены, и без неё
// разметка прошлого теста остаётся в документе — а вместе с ней вторая
// кнопка с тем же именем.
afterEach(cleanup);

const LABELS: PlayerLabels = {
  player: "Аудиоверсия статьи",
  play: "Слушать",
  pause: "Пауза",
  rewind: "Назад на 10 секунд",
  forward: "Вперёд на 30 секунд",
  position: "Положение в записи",
  speed: "Скорость {now}, дальше {next}",
  volume: "Громкость",
  mute: "Выключить звук",
  unmute: "Включить звук",
  follow: "Вести текст за голосом",
  unfollow: "Не вести текст за голосом",
  close: "Закрыть проигрыватель",
  hide: "Скрыть проигрыватель — звук продолжится",
  loading: "Загружается",
  failed: "Запись не загрузилась",
  retry: "Ещё раз",
};

function actions(): AudioActions {
  return {
    toggle: vi.fn(),
    seekTo: vi.fn(),
    nudge: vi.fn(),
    stepSegment: vi.fn(),
    setRate: vi.fn(),
    cycleRate: vi.fn(),
    setVolume: vi.fn(),
    toggleMuted: vi.fn(),
    setFollow: vi.fn(),
    beginScrub: vi.fn(),
    endScrub: vi.fn(),
  };
}

function draw(state: Partial<AudioState> = {}, onClose = vi.fn()) {
  const all = actions();
  const full: AudioState = {
    status: "paused",
    rate: 1,
    volume: 1,
    muted: false,
    follow: true,
    durationSeconds: 754,
    ...state,
  };
  render(
    <PlayerBar
      state={full}
      actions={all}
      clockRef={createRef<HTMLSpanElement>()}
      scrubberRef={createRef<HTMLInputElement>()}
      labels={LABELS}
      onClose={onClose}
    />,
  );
  return { all, onClose };
}

describe("PlayerBar", () => {
  it("представляется целиком и показывает длительность", () => {
    draw();
    expect(screen.getByRole("region", { name: LABELS.player })).toBeDefined();
    // 754 секунды — это 12:34, а не «754» и не «12.5».
    expect(screen.getByText("12:34")).toBeDefined();
  });

  it("называет кнопку по тому, что она сделает", () => {
    draw({ status: "playing" });
    expect(screen.getByRole("button", { name: LABELS.pause })).toBeDefined();
    expect(screen.queryByRole("button", { name: LABELS.play })).toBeNull();
  });

  it("перематывает назад и вперёд на разные шаги", async () => {
    const { all } = draw();
    await userEvent.click(screen.getByRole("button", { name: LABELS.rewind }));
    await userEvent.click(screen.getByRole("button", { name: LABELS.forward }));
    expect(all.nudge).toHaveBeenNthCalledWith(1, -10);
    expect(all.nudge).toHaveBeenNthCalledWith(2, 30);
  });

  it("переключает воспроизведение", async () => {
    const { all } = draw();
    await userEvent.click(screen.getByRole("button", { name: LABELS.play }));
    expect(all.toggle).toHaveBeenCalledOnce();
  });

  it("перебирает скорость нажатием и называет следующую", async () => {
    // Кнопка вместо списка — так просил заказчик. Доступность тогда держится
    // на подписи: она обязана называть и текущее значение, и то, к которому
    // приведёт нажатие, иначе читателю экрана кнопка не сообщает ничего.
    const { all } = draw({ rate: 1 });
    const button = screen.getByRole("button", { name: "Скорость 1, дальше 1.25" });
    await userEvent.click(button);
    expect(all.cycleRate).toHaveBeenCalledOnce();
    expect(button.textContent).toBe("1×");
  });

  it("перебор скорости замыкается в круг", () => {
    expect(nextRate(2)).toBe(RATES[0]);
    expect(nextRate(1)).toBe(1.25);
  });

  it("сообщает состояние слежения за текстом нажатым состоянием кнопки", async () => {
    const { all } = draw({ follow: true });
    const button = screen.getByRole("button", { name: LABELS.unfollow });
    expect(button.getAttribute("aria-pressed")).toBe("true");
    await userEvent.click(button);
    expect(all.setFollow).toHaveBeenCalledWith(false);
  });

  it("предлагает повтор вместо тишины, когда запись не загрузилась", async () => {
    const { all } = draw({ status: "error" });
    expect(screen.getByText(LABELS.failed)).toBeDefined();
    await userEvent.click(screen.getByRole("button", { name: LABELS.retry }));
    expect(all.toggle).toHaveBeenCalledOnce();
  });

  it("прячется, не останавливая звук", async () => {
    // Снять панель и перестать слушать — разные желания: читатель убирает
    // управление, чтобы оно не закрывало текст.
    const { onClose } = draw();
    await userEvent.click(screen.getByRole("button", { name: LABELS.hide }));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("даёт перемотке имя и словесное значение", () => {
    // Ползунок — родной `input[type=range]`: клавиатура, роль и озвучивание
    // значения достаются бесплатно и правильно.
    draw();
    const slider = screen.getByRole("slider", { name: LABELS.position });
    expect(slider.getAttribute("aria-valuetext")).toBe("0:00");
    expect(slider.getAttribute("max")).toBe("754");
  });
});

/**
 * Разметка панели по состояниям и ползунки — характеризационный набор перед
 * разрезом компонента: снимок фиксирует вёрстку, вызовы — что уходит наверх.
 */
describe("PlayerBar: разметка", () => {
  it("совпадает со снимком в каждом состоянии", () => {
    const states: Partial<AudioState>[] = [
      {},
      { status: "playing" },
      { status: "loading" },
      { status: "error" },
      { muted: true, volume: 0.4, follow: false, rate: 1.5, durationSeconds: 0 },
      { volume: 0.35 },
    ];
    for (const state of states) {
      draw(state);
      expect(document.body.innerHTML).toMatchSnapshot(JSON.stringify(state));
      cleanup();
    }
  });

  it("отдаёт перемотку, громкость и звук наверх", () => {
    const { all } = draw();
    const [track, volume] = screen.getAllByRole("slider");
    fireEvent.pointerDown(track);
    fireEvent.change(track, { target: { value: "120" } });
    fireEvent.pointerUp(track);
    fireEvent.keyUp(track, { key: "ArrowRight" });
    fireEvent.change(volume, { target: { value: "0.5" } });
    fireEvent.click(screen.getByRole("button", { name: LABELS.mute }));
    expect(all.beginScrub).toHaveBeenCalledTimes(1);
    expect(all.seekTo).toHaveBeenCalledWith(120);
    expect(all.endScrub).toHaveBeenCalledTimes(2);
    expect(all.setVolume).toHaveBeenCalledWith(0.5);
    expect(all.toggleMuted).toHaveBeenCalledTimes(1);
  });
});
