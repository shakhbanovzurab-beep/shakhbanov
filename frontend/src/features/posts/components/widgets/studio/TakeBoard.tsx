"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { isZero, lengthLabel, norm, plural, type Pt, shift, sub } from "../../../lib/vectors";
import { TAKE_DEFAULT, TAKE_SPAN as SPAN, TAKE_STARTS } from "../../../lib/studio-scenes";
import { Arrow, Craft } from "./Marks";
import { Sheet } from "./Stage";
import { Bar, Button, Frame, Note, Readout, Rita, Row, Stepper } from "./Panel";
import { useMotion } from "./motion";

/**
 * Дубль: три самолётика и одна команда на всех.
 *
 * Блок открывает урок — до координат, до осей и до определения. Работает он на
 * одну мысль: команда состоит ровно из двух вещей, «куда» и «насколько», и в
 * ней не сказано, откуда её выполнять. Поэтому самолётиков три и стоят они
 * вразнобой: одна команда, поданная всем сразу, показывает свободный перенос
 * убедительнее любого абзаца. Осей здесь нет намеренно — они превратили бы
 * разговор о направлении в подсчёт клеток от центра.
 */

const FLIGHT_MS = 760;

const T = {
  ru: {
    title: "Монтажный стол: три самолётика и одна команда на всех",
    idle: "«КАДР-7» не понимает слова «туда». Он понимает смещение: куда и насколько. Задайте его — потяните за остриё стрелки или нажимайте на счётчики.",
    zero: "Ноль клеток в никуда. Прогнала. Все трое ровно там же, где стояли, — формально это тоже дубль.",
    flown: "Прогнала. Все трое сдвинулись одинаково, хотя стояли в разных местах кадра. Команда одна, и в ней нет ни слова о том, откуда стартовать.",
    far: "Прогнала. Обратите внимание: стрелки разъехались по листу, но остались одинаковыми — той же длины и в ту же сторону.",
    play: "Прогнать дубль",
    again: "Прогнать ещё раз",
    reset: "Вернуть на старт",
    how: "насколько",
    where: "куда",
    cell: ["клетка", "клетки", "клеток"] as const,
    dirs: ["вправо", "вправо-вверх", "вверх", "влево-вверх", "влево", "влево-вниз", "вниз", "вправо-вниз"] as const,
    nowhere: "никуда",
    x: "по горизонтали",
    y: "по вертикали",
  },
  en: {
    title: "Editing desk: three planes and one command for all of them",
    idle: "KADR-7 does not understand «over there». It understands a displacement: which way and how far. Set one — drag the arrow tip or use the steppers.",
    zero: "Zero cells to nowhere. Played. All three are exactly where they stood — formally that is a take too.",
    flown: "Played. All three moved identically although they stood in different places. There is one command, and it says nothing about where to start.",
    far: "Played. Note that the arrows drifted apart across the sheet yet stayed identical — same length, same way.",
    play: "Play the take",
    again: "Play it again",
    reset: "Back to the start",
    how: "how far",
    where: "which way",
    cell: ["cell", "cells", "cells"] as const,
    dirs: ["right", "up and right", "up", "up and left", "left", "down and left", "down", "down and right"] as const,
    nowhere: "nowhere",
    x: "horizontally",
    y: "vertically",
  },
} as const;

/** Границы команды: при них ни одна из трёх стрелок не вылезает за лист. */
const LO_X = -SPAN - Math.min(...TAKE_STARTS.map((p) => p.x));
const HI_X = SPAN - Math.max(...TAKE_STARTS.map((p) => p.x));
const LO_Y = -SPAN - Math.min(...TAKE_STARTS.map((p) => p.y));
const HI_Y = SPAN - Math.max(...TAKE_STARTS.map((p) => p.y));

const clamp = (n: number, lo: number, hi: number): number => Math.min(Math.max(n, lo), hi);
const fit = (v: Pt): Pt => ({ x: clamp(v.x, LO_X, HI_X), y: clamp(v.y, LO_Y, HI_Y) });

const lerp = (a: Pt, b: Pt, k: number): Pt => ({ x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k });

/** Словесное направление: восемь румбов хватает, чтобы описать команду вслух. */
function compass(v: Pt, dirs: readonly string[]): string {
  const step = Math.round(Math.atan2(v.y, v.x) / (Math.PI / 4));
  return dirs[((step % 8) + 8) % 8] ?? dirs[0] ?? "";
}

export function TakeBoard({ locale }: { readonly locale: Locale }) {
  const t = locale === "en" ? T.en : T.ru;
  const motion = useMotion();
  const [cmd, setCmd] = useState<Pt>(TAKE_DEFAULT);
  const [flown, setFlown] = useState(0);
  const [progress, setProgress] = useState(1);
  const [flying, setFlying] = useState(false);
  const timer = useRef<number | null>(null);

  const stop = useCallback(() => {
    if (timer.current !== null) cancelAnimationFrame(timer.current);
    timer.current = null;
  }, []);

  useEffect(() => stop, [stop]);

  const play = useCallback(() => {
    stop();
    if (!motion) {
      // Движение выключено читателем: дубль всё равно состоялся, просто его
      // показывают результатом, а не проплывом.
      setProgress(1);
      setFlown((n) => n + 1);
      return;
    }
    setFlying(true);
    setProgress(0);
    const started = performance.now();
    const tick = (now: number) => {
      const k = Math.min((now - started) / FLIGHT_MS, 1);
      setProgress(k);
      if (k < 1) {
        timer.current = requestAnimationFrame(tick);
        return;
      }
      timer.current = null;
      setFlying(false);
      setFlown((n) => n + 1);
    };
    timer.current = requestAnimationFrame(tick);
  }, [motion, stop]);

  const reset = useCallback(() => {
    stop();
    setFlying(false);
    setProgress(1);
    setFlown(0);
  }, [stop]);

  // Перетаскивание тянет остриё первой стрелки; остальные две повторяют её.
  const drag = useCallback(
    (p: Pt) => {
      if (flying) return;
      const first = TAKE_STARTS[0];
      if (first === undefined) return;
      setCmd(fit(sub(p, first)));
      setProgress(1);
      setFlown(0);
    },
    [flying],
  );

  const step = useCallback(
    (next: Pt) => {
      if (flying) return;
      setCmd(fit(next));
      setProgress(1);
      setFlown(0);
    },
    [flying],
  );

  const still = isZero(cmd);
  const shownK = flown > 0 && !flying ? 1 : flying ? progress : 0;
  const heading = still ? 0 : Math.atan2(cmd.y, cmd.x);

  const line = flown === 0 ? t.idle : still ? t.zero : flown === 1 ? t.flown : t.far;

  return (
    <Frame>
      <Sheet span={SPAN} title={t.title} onGrab={drag} onMove={drag}>
        {TAKE_STARTS.map((start, i) => {
          const end = shift(start, cmd);
          return (
            <g key={i}>
              <Arrow span={SPAN} from={start} to={end} tone={i === 0 ? "accent" : "dim"} />
              <Craft span={SPAN} at={lerp(start, end, shownK)} heading={heading} tone={i === 0 ? "accent" : "ink"} />
            </g>
          );
        })}
      </Sheet>

      <Bar>
        <Row>
          <Stepper label={t.x} value={cmd.x} min={LO_X} max={HI_X} onChange={(x) => step({ x, y: cmd.y })} />
          <Stepper label={t.y} value={cmd.y} min={LO_Y} max={HI_Y} onChange={(y) => step({ x: cmd.x, y })} />
        </Row>

        <Readout
          label={t.how}
          value={
            still
              ? "0"
              : `${lengthLabel(cmd, locale === "en" ? "." : ",")} ${plural(norm(cmd), t.cell[0], t.cell[1], t.cell[2])}`
          }
          strong
        />
        <Readout label={t.where} value={still ? t.nowhere : compass(cmd, t.dirs)} strong />

        <Row>
          <Button onClick={play} kind="solid" disabled={flying}>
            {flown === 0 ? t.play : t.again}
          </Button>
          <Button onClick={reset} disabled={flying || flown === 0}>
            {t.reset}
          </Button>
        </Row>

        <Rita locale={locale}>{line}</Rita>
        {flown > 1 && !still ? (
          <Note tone="good">
            {locale === "en"
              ? "Two identical takes from three different places. Whatever this command is, it is not an address."
              : "Два одинаковых дубля из трёх разных мест. Что бы эта команда ни была, адресом она точно не является."}
          </Note>
        ) : null}
      </Bar>
    </Frame>
  );
}
