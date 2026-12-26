"use client";

import { useCallback, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { isZero, num, type Pt, row, shift, sub } from "../../../lib/vectors";
import { KEYS_END, KEYS_NUDGE, KEYS_SPAN as SPAN, KEYS_START } from "../../../lib/studio-scenes";
import { Arrow, Craft } from "./Marks";
import { Chart } from "./Stage";
import { Bar, Button, Frame, Note, Readout, Rita, Row } from "./Panel";

/**
 * Ключевые кадры: два кадра рядом и смещение между ними.
 *
 * Два отдельных холста вместо одного с точками A и B — не оформление. Именно
 * так вектор и появляется в работе: в одном кадре самолётик здесь, в следующем
 * там, а вектор — это разница, которой ни в одном из кадров не видно. На общей
 * плоскости A и B выглядят двумя равноправными точками, и вопрос «что тут
 * вычитать из чего» приходится задавать словами.
 *
 * Кнопка «сдвинуть оба кадра» существует ради одной строчки на панели: пара
 * координат вектора при этом не меняется, хотя обе точки уехали.
 */

const T = {
  ru: {
    one: "Кадр 61",
    two: "Кадр 62",
    lead: "Перетащите самолётик в каждом кадре и следите за нижней строкой панели. Потом сдвиньте оба кадра разом — и посмотрите, какая из трёх пар чисел на это не отреагирует.",
    posA: "Самолётик в кадре 61",
    posB: "Самолётик в кадре 62",
    move: "Смещение между кадрами",
    nudge: "Сдвинуть оба кадра разом",
    reset: "Вернуть как было",
    still: "В обоих кадрах самолётик на одном месте: смещение нулевое, и это законный вектор — просто он ничего не делает.",
    moved: "Обе точки уехали, а смещение осталось прежним. Вектор не помнит, где его отложили: он помнит только разницу.",
    hint: "Смещение считается вычитанием: из координат второго кадра вычитаются координаты первого. По каждой оси отдельно.",
  },
  en: {
    one: "Frame 61",
    two: "Frame 62",
    lead: "Drag the plane in each frame and watch the bottom line of the panel. Then shift both frames at once and see which of the three pairs does not react.",
    posA: "Plane in frame 61",
    posB: "Plane in frame 62",
    move: "Displacement between frames",
    nudge: "Shift both frames at once",
    reset: "Put it back",
    still: "The plane sits in the same place in both frames: the displacement is zero, and that is a lawful vector — it simply does nothing.",
    moved: "Both points moved and the displacement stayed the same. A vector does not remember where it was drawn: it remembers only the difference.",
    hint: "The displacement is a subtraction: the second frame's coordinates minus the first frame's, one axis at a time.",
  },
} as const;

const clamp = (n: number): number => Math.min(Math.max(n, -SPAN), SPAN);
const inside = (p: Pt): boolean => Math.abs(p.x) <= SPAN && Math.abs(p.y) <= SPAN;

export function KeysBoard({ locale }: { readonly locale: Locale }) {
  const t = locale === "en" ? T.en : T.ru;
  const [a, setA] = useState<Pt>(KEYS_START);
  const [b, setB] = useState<Pt>(KEYS_END);
  const [nudged, setNudged] = useState(false);

  const v = sub(b, a);

  const nudge = useCallback(() => {
    // Двигаются оба кадра на одно и то же — иначе смещение изменится, и весь
    // смысл кнопки пропадёт. Если сдвиг не помещается, он не делается вовсе.
    const na = shift(a, KEYS_NUDGE);
    const nb = shift(b, KEYS_NUDGE);
    if (!inside(na) || !inside(nb)) return;
    setA(na);
    setB(nb);
    setNudged(true);
  }, [a, b]);

  const reset = useCallback(() => {
    setA(KEYS_START);
    setB(KEYS_END);
    setNudged(false);
  }, []);

  const canNudge = inside(shift(a, KEYS_NUDGE)) && inside(shift(b, KEYS_NUDGE));
  const heading = isZero(v) ? 0 : Math.atan2(v.y, v.x);

  return (
    <Frame>
      <div className="sw-pair">
        <div className="sw-pane">
          <span className="sw-pane-name">{t.one}</span>
          <Chart
            span={SPAN}
            title={t.posA}
            onGrab={(p) => setA({ x: clamp(p.x), y: clamp(p.y) })}
            onMove={(p) => setA({ x: clamp(p.x), y: clamp(p.y) })}
          >
            <Craft span={SPAN} at={a} heading={heading} tone="accent" label="A" />
          </Chart>
        </div>

        <div className="sw-pane">
          <span className="sw-pane-name">{t.two}</span>
          <Chart
            span={SPAN}
            title={t.posB}
            onGrab={(p) => setB({ x: clamp(p.x), y: clamp(p.y) })}
            onMove={(p) => setB({ x: clamp(p.x), y: clamp(p.y) })}
          >
            {/* Призрак прошлого кадра и стрелка между ними: без них разница
                остаётся числом на панели и не превращается в картинку. */}
            <Craft span={SPAN} at={a} heading={heading} tone="ghost" />
            <Arrow span={SPAN} from={a} to={b} tone="accent" dashed />
            <Craft span={SPAN} at={b} heading={heading} tone="accent" label="B" />
          </Chart>
        </div>
      </div>

      <Bar>
        <Rita locale={locale}>{t.lead}</Rita>
        <Readout label={t.posA} value={row(a)} />
        <Readout label={t.posB} value={row(b)} />
        <Readout
          label={t.move}
          value={`(${num(b.x)} − ${num(a.x)}, ${num(b.y)} − ${num(a.y)}) = ${row(v)}`}
          strong
        />
        <Row>
          <Button onClick={nudge} kind="solid" disabled={!canNudge}>
            {t.nudge}
          </Button>
          <Button onClick={reset}>{t.reset}</Button>
        </Row>
        {isZero(v) ? <Note tone="plain">{t.still}</Note> : null}
        {nudged && !isZero(v) ? <Note tone="good">{t.moved}</Note> : null}
        {!nudged && !isZero(v) ? <Note tone="plain">{t.hint}</Note> : null}
      </Bar>
    </Frame>
  );
}
