"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { isZero, lengthIsExact, lengthLabel, norm, type Pt, row, shift } from "../../../lib/vectors";
import { SPEED_DEFAULT, SPEED_LIMIT, SPEED_SPAN as SPAN } from "../../../lib/studio-scenes";
import { Arrow, Craft } from "./Marks";
import { Chart } from "./Stage";
import { Bar, Button, Frame, Note, Readout, Rita, Row, Stepper } from "./Panel";
import { useMotion } from "./motion";

/**
 * Скорость: длина вектора, показанная калькой.
 *
 * Калька — приём из настоящей анимации: соседние кадры кладут друг на друга и
 * смотрят на промежутки. Промежуток здесь ровно равен длине вектора, поэтому
 * блок не рассказывает про теорему Пифагора, а показывает, зачем её считают:
 * пока длина мала, самолётик летит, а после порога он начинает не лететь, а
 * появляться в новых местах. Никакой другой характеристики для этого не нужно
 * — направление на рябь не влияет вовсе, и это тоже видно.
 */

const TICK_MS = 140;
const START: Pt = { x: -SPAN + 1, y: -SPAN + 1 };

const T = {
  ru: {
    title: "Калька: где самолётик окажется в каждом следующем кадре",
    lead: "Задайте смещение за кадр. Полупрозрачные самолётики — это калька: положение в каждом следующем кадре. Смотрите не на стрелку, а на промежутки между ними.",
    coords: "Смещение за кадр",
    len: "Длина смещения",
    pyth: "Как считается",
    limit: "Предел студии",
    smooth: "Промежутки мелкие, глаз достраивает движение — это полёт. Так и должно выглядеть.",
    rough: "Промежутки больше предела: самолётик не летит, а появляется в новых местах. На экране это рябь, и заметно её сразу.",
    zero: "Смещение нулевое: калька схлопнулась в одну точку. Длина ноль, направления нет, движения тоже нет.",
    play: "Проиграть",
    pause: "Остановить",
    cells: "клеток",
    x: "по горизонтали",
    y: "по вертикали",
    same: "Обратите внимание: длину меняет и знак, и порядок координат — а вот рябь зависит только от длины. Разверните смещение в другую сторону, сохранив числа, и картина не изменится.",
  },
  en: {
    title: "Onion skin: where the plane lands on each following frame",
    lead: "Set the per-frame displacement. The translucent planes are the onion skin: the position on every following frame. Look at the gaps, not at the arrow.",
    coords: "Displacement per frame",
    len: "Length of the displacement",
    pyth: "How it is computed",
    limit: "Studio limit",
    smooth: "The gaps are small, the eye fills in the motion — this is flight. That is how it should look.",
    rough: "The gaps exceed the limit: the plane is not flying, it is appearing in new places. On screen that is strobing, and it shows instantly.",
    zero: "The displacement is zero: the onion skin collapsed to a point. Length zero, no direction, no motion either.",
    play: "Play",
    pause: "Stop",
    cells: "cells",
    x: "horizontally",
    y: "vertically",
    same: "Note that sign and coordinate order both change the direction — while the strobing depends on length alone. Flip the displacement the other way keeping the digits, and the picture does not change.",
  },
} as const;

const inside = (p: Pt): boolean => Math.abs(p.x) <= SPAN && Math.abs(p.y) <= SPAN;
const clamp = (n: number): number => Math.min(Math.max(n, -SPAN), SPAN);

export function SpeedBoard({ locale }: { readonly locale: Locale }) {
  const t = locale === "en" ? T.en : T.ru;
  const motion = useMotion();
  const [v, setV] = useState<Pt>(SPEED_DEFAULT);
  const [running, setRunning] = useState(true);
  const [frame, setFrame] = useState(0);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  /** Положения на кальке: пока следующий кадр не вышел за край поля. */
  const skin = useMemo(() => {
    const out: Pt[] = [START];
    if (isZero(v)) return out;
    let p = START;
    // Предел на всякий случай: при очень мелком смещении калька иначе
    // растянулась бы на сотни кадров и залила поле целиком.
    for (let i = 0; i < 60; i += 1) {
      const next = shift(p, v);
      if (!inside(next)) break;
      out.push(next);
      p = next;
    }
    return out;
  }, [v]);

  useEffect(() => {
    // Калька и без хода показывает главное — промежутки между кадрами.
    if (!motion || !running || skin.length < 2) return;
    timer.current = setInterval(() => setFrame((n) => n + 1), TICK_MS);
    return () => {
      if (timer.current !== null) clearInterval(timer.current);
      timer.current = null;
    };
  }, [motion, running, skin.length]);

  const set = useCallback((next: Pt) => {
    setV({ x: clamp(next.x), y: clamp(next.y) });
    setFrame(0);
  }, []);

  const still = isZero(v);
  const len = norm(v);
  const rough = len > SPEED_LIMIT;
  const at = skin[skin.length < 2 ? 0 : frame % skin.length] ?? START;
  const heading = still ? 0 : Math.atan2(v.y, v.x);

  return (
    <Frame>
      <Chart
        span={SPAN}
        title={t.title}
        onGrab={(p) => set(p)}
        onMove={(p) => set(p)}
      >
        {/* Калька шагает в одну сторону, поэтому положение уникально и
            годится в ключ лучше порядкового номера. */}
        {skin.map((p) => (
          <Craft key={`${p.x}:${p.y}`} span={SPAN} at={p} heading={heading} tone="ghost" />
        ))}
        <Arrow span={SPAN} from={START} to={shift(START, v)} tone={rough ? "bad" : "accent"} />
        <Craft span={SPAN} at={at} heading={heading} tone={rough ? "bad" : "accent"} />
      </Chart>

      <Bar>
        <Rita locale={locale}>{t.lead}</Rita>
        <Row>
          <Stepper label={t.x} value={v.x} min={-SPAN} max={SPAN} onChange={(x) => set({ x, y: v.y })} />
          <Stepper label={t.y} value={v.y} min={-SPAN} max={SPAN} onChange={(y) => set({ x: v.x, y })} />
        </Row>
        <Readout label={t.coords} value={row(v)} />
        <Readout
          label={t.pyth}
          value={`√(${v.x * v.x} + ${v.y * v.y})`}
        />
        <Readout
          label={t.len}
          value={`${lengthIsExact(v) ? "" : "≈ "}${lengthLabel(v, locale === "en" ? "." : ",")}`}
          strong
        />
        <Readout label={t.limit} value={`${SPEED_LIMIT} ${t.cells}`} />
        <Row>
          <Button onClick={() => setRunning((r) => !r)} kind="solid" disabled={still || !motion}>
            {running ? t.pause : t.play}
          </Button>
        </Row>
        <Note tone={still ? "plain" : rough ? "bad" : "good"}>{still ? t.zero : rough ? t.rough : t.smooth}</Note>
        {!still ? <Note tone="plain">{t.same}</Note> : null}
      </Bar>
    </Frame>
  );
}
