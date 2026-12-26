"use client";

import { useCallback, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { row3, same3, type Pt, type Vec3 } from "../../../lib/vectors";
import { VIEWS_SPAN as SPAN, VIEWS_TARGETS } from "../../../lib/studio-scenes";
import { say } from "../../../lib/studio-lesson-model";
import { Arrow } from "./Marks";
import { Chart } from "./Stage";
import { Bar, Button, Frame, Note, Readout, Rita, Row, Track } from "./Panel";

/**
 * Три вида: как трёхмерный вектор выглядит на плоском экране.
 *
 * Вместо одной аксонометрической сцены, которую можно повернуть, здесь три
 * ортогональные проекции — ровно то, в чём работают на монтаже и в
 * трёхмерных редакторах. Причина не в достоверности: в аксонометрии читатель
 * продолжает читать координаты по картинке, потому что картинка правдоподобна.
 * Три вида отнимают эту возможность честно — каждый показывает ровно две
 * координаты из трёх, и собрать третью можно только по осям.
 *
 * Последнее задание кладёт вектор на ось целиком: в двух видах из трёх он
 * вырождается в точку. Ради этого кадра блок и написан.
 */

const ZERO2: Pt = { x: 0, y: 0 };

const T = {
  ru: {
    top: "Вид сверху",
    front: "Вид спереди",
    side: "Вид сбоку",
    topAlt: "Вид сверху: горизонтальная ось x, вертикальная ось y",
    frontAlt: "Вид спереди: горизонтальная ось x, вертикальная ось z",
    sideAlt: "Вид сбоку: горизонтальная ось y, вертикальная ось z",
    lead: "Тяните стрелку в любом из трёх видов. Каждый показывает ровно две координаты из трёх — третью придётся собрать в соседнем.",
    target: "Собрать вектор",
    current: "Сейчас собрано",
    next: "Дальше",
    done: "Все три собраны. Координаты всё это время жили на осях, а не на картинке: вид можно сменить, числа от этого не меняются.",
    solved: "Собрано",
    progress: "Пройдено заданий",
    order: "Порядок координат — x, y, z, и он не обсуждается: «КАДР-7» читает их по местам, а не по смыслу.",
  },
  en: {
    top: "Top view",
    front: "Front view",
    side: "Side view",
    topAlt: "Top view: horizontal axis x, vertical axis y",
    frontAlt: "Front view: horizontal axis x, vertical axis z",
    sideAlt: "Side view: horizontal axis y, vertical axis z",
    lead: "Drag the arrow in any of the three views. Each one shows exactly two coordinates out of three — the third has to be assembled next door.",
    target: "Build the vector",
    current: "Currently built",
    next: "Next",
    done: "All three done. The coordinates lived on the axes all along, not in the picture: change the view and the numbers stay put.",
    solved: "Built",
    progress: "Tasks completed",
    order: "The coordinate order is x, y, z, and it is not up for discussion: KADR-7 reads them by position, not by meaning.",
  },
} as const;

const clamp = (n: number): number => Math.min(Math.max(n, -SPAN), SPAN);

export function ViewsBoard({ locale }: { readonly locale: Locale }) {
  const t = locale === "en" ? T.en : T.ru;
  const [v, setV] = useState<Vec3>({ x: 0, y: 0, z: 0 });
  const [step, setStep] = useState(0);

  const target = VIEWS_TARGETS[step];
  const hit = target !== undefined && same3(v, target.at);
  const last = step >= VIEWS_TARGETS.length - 1;

  // Каждый вид правит свою пару координат и не трогает третью: иначе
  // перетаскивание в одном окне ломало бы уже собранное в соседнем.
  const fromTop = useCallback((p: Pt) => setV((c) => ({ x: clamp(p.x), y: clamp(p.y), z: c.z })), []);
  const fromFront = useCallback((p: Pt) => setV((c) => ({ x: clamp(p.x), y: c.y, z: clamp(p.y) })), []);
  const fromSide = useCallback((p: Pt) => setV((c) => ({ x: c.x, y: clamp(p.x), z: clamp(p.y) })), []);

  const advance = useCallback(() => {
    setStep((n) => n + 1);
    setV({ x: 0, y: 0, z: 0 });
  }, []);

  return (
    <Frame>
      <div className="sw-views">
        <div className="sw-pane">
          <span className="sw-pane-name">{t.top}</span>
          <Chart span={SPAN} title={t.topAlt} names={["x", "y"]} onGrab={fromTop} onMove={fromTop}>
            <Arrow span={SPAN} from={ZERO2} to={{ x: v.x, y: v.y }} tone={hit ? "good" : "accent"} />
          </Chart>
        </div>
        <div className="sw-pane">
          <span className="sw-pane-name">{t.front}</span>
          <Chart span={SPAN} title={t.frontAlt} names={["x", "z"]} onGrab={fromFront} onMove={fromFront}>
            <Arrow span={SPAN} from={ZERO2} to={{ x: v.x, y: v.z }} tone={hit ? "good" : "accent"} />
          </Chart>
        </div>
        <div className="sw-pane">
          <span className="sw-pane-name">{t.side}</span>
          <Chart span={SPAN} title={t.sideAlt} names={["y", "z"]} onGrab={fromSide} onMove={fromSide}>
            <Arrow span={SPAN} from={ZERO2} to={{ x: v.y, y: v.z }} tone={hit ? "good" : "accent"} />
          </Chart>
        </div>
      </div>

      <Bar>
        <Rita locale={locale}>{t.lead}</Rita>
        <Track done={step + (hit ? 1 : 0)} total={VIEWS_TARGETS.length} label={t.progress} />
        {target === undefined ? (
          <Note tone="good">{t.done}</Note>
        ) : (
          <>
            <Readout label={t.target} value={row3(target.at)} strong />
            <Readout label={t.current} value={row3(v)} />
            {hit ? (
              <>
                <Note tone="good">{say(target.note, locale)}</Note>
                {last ? null : (
                  <Row>
                    <Button onClick={advance} kind="solid">
                      {t.next}
                    </Button>
                  </Row>
                )}
              </>
            ) : (
              <Note tone="plain">{t.order}</Note>
            )}
            {hit && last ? <Note tone="good">{t.done}</Note> : null}
          </>
        )}
      </Bar>
    </Frame>
  );
}
