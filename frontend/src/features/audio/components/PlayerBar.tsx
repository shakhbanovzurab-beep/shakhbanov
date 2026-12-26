"use client";

import { useSyncExternalStore } from "react";
import { createPortal } from "react-dom";

import { FORWARD_SECONDS, nextRate, REWIND_SECONDS, type AudioActions, type AudioHandle, type AudioState } from "../lib/player";
import {
  ChevronIcon,
  CloseIcon,
  FollowIcon,
  PauseIcon,
  PlayIcon,
  SpinnerIcon,
} from "./icons";
import { ROUND } from "./player-classes";
import { PlayerScrubber } from "./PlayerScrubber";
import { VolumeControl } from "./VolumeControl";

export type PlayerLabels = {
  readonly player: string;
  readonly play: string;
  readonly pause: string;
  readonly rewind: string;
  readonly forward: string;
  readonly position: string;
  /** Шаблон «Скорость {now}, дальше {next}» — кнопка перебирает значения. */
  readonly speed: string;
  readonly volume: string;
  readonly mute: string;
  readonly unmute: string;
  readonly follow: string;
  readonly unfollow: string;
  readonly close: string;
  readonly hide: string;
  readonly loading: string;
  readonly failed: string;
  readonly retry: string;
};

/** «Скорость 1×, дальше 1.25×» — кнопка обязана называть и то и другое. */
function speedLabel(template: string, now: number, next: number): string {
  return template.replace("{now}", `${now}`).replace("{next}", `${next}`);
}

/** Подписка без событий: цель портала не меняется за время жизни страницы. */
const _forever = () => () => {};
/** В браузере портал живёт в `body` — снаружи контейнера с container queries. */
const _bodyNow = () => document.body;
/** На сервере тела документа нет, и панель не рисуется вовсе. */
const _bodyOnServer = () => null;

type PlayerBarProps = {
  readonly state: AudioState;
  readonly actions: AudioActions;
  readonly clockRef: AudioHandle["clockRef"];
  readonly scrubberRef: AudioHandle["scrubberRef"];
  readonly labels: PlayerLabels;
  readonly onClose: () => void;
};

/** Кнопка перемотки: шеврон и число секунд рядом, одной группой. */
const SEEK =
  "flex h-9 shrink-0 items-center gap-0.5 rounded-full px-2 text-[13px] font-bold " +
  "text-[var(--color-text)] transition-[background-color] hover:bg-[var(--color-surface)] " +
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-accent)]";

/**
 * Панель проигрывателя.
 *
 * Плавающая снизу и на всю ширину колонки текста, а не врезанная в страницу:
 * слушают статью, прокручивая её, и управление обязано оставаться под рукой
 * на любой высоте. Снизу, а не сверху, потому что сверху уже стоит полоса
 * прогресса чтения и шапка сайта.
 *
 * Рисуется порталом в `body`, и это не выбор, а необходимость. На корне
 * публичной части (`.app`) стоит `container-type: inline-size` ради
 * container queries, а он делает элемент содержащим блоком для
 * `position: fixed` — панель внутри статьи отсчитывала бы низ от высоты
 * документа, а не от окна, и оказывалась в девяти тысячах пикселей под
 * экраном. Видна была только подсветка; управления читатель не находил
 * вовсе. Остальные плавающие слои сайта — палитра, панель Leo, плашка о
 * печеньях — вынесены наружу `.app` в самом макете; статья такой
 * возможности не имеет, и портал заменяет её.
 *
 * Показ положения и времени идёт мимо React — значения пишутся напрямую в
 * элементы по ссылкам, — поэтому здесь нет ни одного состояния, меняющегося
 * во время воспроизведения. Перерисовка случается только от действий
 * читателя: пауза, скорость, громкость, слежение.
 */
export function PlayerBar({
  state,
  actions,
  clockRef,
  scrubberRef,
  labels,
  onClose,
}: PlayerBarProps) {
  // Цель портала берётся снимком, а не чтением `document` при отрисовке: на
  // сервере его не существует, и обращение к нему в теле компонента — ошибка
  // независимо от того, что сегодня этот компонент рисуется только на клиенте.
  // Завтра его вызовут иначе, и падение случится там, где его никто не ждёт.
  //
  // Снимок, а не эффект с состоянием: `setState` в эффекте порождает вторую
  // отрисовку сразу за первой. Подписка пустая — `body` не меняется.
  const host = useSyncExternalStore(_forever, _bodyNow, _bodyOnServer);

  const { status, durationSeconds } = state;
  const isPlaying = status === "playing";
  const isBusy = status === "loading";
  const isBroken = status === "error";

  if (host === null) return null;

  return createPortal(
    <section
      aria-label={labels.player}
      className="aud-player pointer-events-none fixed inset-x-0 bottom-0 z-40 pb-[max(14px,env(safe-area-inset-bottom))]"
    >
      {/* Ширина и левый край берутся у колонки текста: измеряет их движок и
          пишет в свойства корня. Панель встаёт ровно под цитатой и врезками
          статьи, а не посреди окна — на широком экране колонка смещена влево
          от центра, и центрированная панель выглядела приклеенной к чужой
          сетке. Запасные значения на случай, если текста на странице нет. */}
      <div className="aud-card pointer-events-auto flex flex-col gap-2 rounded-[26px] border border-[var(--color-divider)] bg-[color-mix(in_srgb,var(--color-bg)_92%,transparent)] px-4 py-3 shadow-[var(--shadow-lg)] backdrop-blur-xl">
        {isBroken ? (
          <p className="flex items-center justify-between gap-3 text-[14px]">
            <span className="opacity-80">{labels.failed}</span>
            <button
              type="button"
              onClick={actions.toggle}
              className="rounded-full bg-[var(--color-accent)] px-4 py-1.5 text-[13px] font-bold text-[var(--color-on-accent)]"
            >
              {labels.retry}
            </button>
          </p>
        ) : null}

        <PlayerScrubber
          actions={actions}
          clockRef={clockRef}
          scrubberRef={scrubberRef}
          durationSeconds={durationSeconds}
          label={labels.position}
        />

        <div className="flex items-center gap-1">
          <button
            type="button"
            className={SEEK}
            aria-label={labels.rewind}
            title={labels.rewind}
            onClick={() => actions.nudge(-REWIND_SECONDS)}
          >
            <ChevronIcon className="size-[15px]" back />
            <span className="tabular-nums">{REWIND_SECONDS}</span>
          </button>

          <button
            type="button"
            onClick={actions.toggle}
            aria-label={isPlaying ? labels.pause : labels.play}
            title={isPlaying ? labels.pause : labels.play}
            className="grid size-12 shrink-0 place-items-center rounded-full bg-[var(--color-accent)] text-[var(--color-on-accent)] shadow-[var(--shadow-sm)] transition-transform hover:scale-[1.04] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-accent)] active:scale-95"
          >
            {isBusy ? (
              <SpinnerIcon className="aud-spin size-6" />
            ) : isPlaying ? (
              <PauseIcon className="size-6" />
            ) : (
              <PlayIcon className="size-6" />
            )}
          </button>

          <button
            type="button"
            className={SEEK}
            aria-label={labels.forward}
            title={labels.forward}
            onClick={() => actions.nudge(FORWARD_SECONDS)}
          >
            <span className="tabular-nums">{FORWARD_SECONDS}</span>
            <ChevronIcon className="size-[15px]" />
          </button>

          <span aria-hidden className="flex-1" />

          <button
            type="button"
            onClick={actions.cycleRate}
            aria-label={speedLabel(labels.speed, state.rate, nextRate(state.rate))}
            title={speedLabel(labels.speed, state.rate, nextRate(state.rate))}
            /* Наведение — подмешиванием цвета текста к подложке, а не готовым
               нейтральным тоном: нейтральные объявлены только в светлой теме,
               и в тёмной кнопка красилась светло-серым под светлым текстом —
               надпись пропадала совсем. Смесь верна в обеих темах по
               построению. */
            className="h-9 shrink-0 rounded-full bg-[var(--color-surface)] px-3 text-[13px] font-bold tabular-nums transition-[background-color] hover:bg-[color-mix(in_srgb,var(--color-text)_12%,var(--color-surface))] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-accent)]"
          >
            {state.rate}×
          </button>

          {/* Громкость только там, где её нечем задать иначе: на телефоне
              есть кнопки громкости, а iOS и вовсе запрещает менять её из
              скрипта — ползунок там был бы неработающим элементом.

              Ширина окна, а не контейнера статьи: панель вынесена порталом в
              `body`, то есть наружу `.app`, и container query по нему здесь
              не срабатывает вовсе — громкость пропадала и на широком экране. */}
          <VolumeControl state={state} actions={actions} labels={labels} />

          <button
            type="button"
            className={ROUND}
            aria-pressed={state.follow}
            aria-label={state.follow ? labels.unfollow : labels.follow}
            title={state.follow ? labels.unfollow : labels.follow}
            onClick={() => actions.setFollow(!state.follow)}
          >
            <FollowIcon
              className={
                state.follow ? "size-[21px] text-[var(--color-accent)]" : "size-[21px] opacity-55"
              }
            />
          </button>

          <button
            type="button"
            className={ROUND}
            aria-label={labels.hide}
            title={labels.hide}
            onClick={onClose}
          >
            <CloseIcon className="size-[19px]" />
          </button>
        </div>
      </div>
    </section>,
    host,
  );
}
