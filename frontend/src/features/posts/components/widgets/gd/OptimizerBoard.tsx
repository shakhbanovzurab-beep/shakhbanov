"use client";

import { useId, useMemo, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { loss } from "../../../lib/gd";
import { trajectory } from "../../../lib/gd-steps";
import { Board, Cell, Controls, Readout, Slider, Stage, Verdict } from "../parts";
import { Field } from "./Field";
import { px, py, trailPath, VIEW } from "./geometry";
import { TEXT } from "./optimizer-text";
import { LossDecayChart } from "./LossDecayChart";
import { BEST, CURVE, DATA, FLOOR, FROM, RACE, WIN, decay } from "./optimizer-race";

/**
 * Четыре правила шага на одной и той же вытянутой чаше.
 *
 * Обычный разбор оптимизаторов заканчивается словами «Adam лучше», и это
 * неправда ровно настолько, насколько её нельзя проверить. Здесь проверить
 * можно: те же данные, та же начальная точка, та же скорость обучения, и
 * единственная разница — правило, по которому из градиента получается шаг.
 *
 * Открывается при этом не то, что обещают статьи. На коротком забеге инерция
 * **проигрывает** обычному спуску: накопленная скорость проносит точку мимо
 * дна поперёк ложбины, и первые полсотни шагов уходят на качание. Adam
 * стартует медленнее всех, потому что его первые шаги равны η независимо от
 * того, насколько крут склон. А выигрывает Nesterov, которого в популярных
 * разборах обычно нет вовсе.
 *
 * Отсюда и ползунок числа итераций: без него доска показала бы один момент
 * забега и выдала бы его за итог.
 */

export function OptimizerBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [rate, setRate] = useState(0.05);
  const [steps, setSteps] = useState(120);

  const runs = useMemo(
    () =>
      RACE.map((entry) => {
        const run = trajectory(DATA, FROM, entry.id, rate, steps);
        return { entry, run, values: decay(run.trail) };
      }),
    [rate, steps],
  );

  // Кто ближе ко дну прямо сейчас. Смысл доски в том, что ответ меняется по
  // ходу забега, и назвать его числом стоит прямо на табло.
  let best = runs[0];
  for (const item of runs) {
    if (loss(DATA, item.run.p) < loss(DATA, best.run.p)) best = item;
  }
  const leader = best.entry;

  const verdict = steps < 80 ? t.verdictEarly : steps < 200 ? t.verdictLate : t.verdictFar;

  return (
    <Board>
      <Stage>
        <p className="mtb-caption">{t.map}</p>
        <figure className="mtb-plot gd-map">
          <svg
            viewBox={`0 0 ${VIEW} ${VIEW}`}
            preserveAspectRatio="xMidYMid meet"
            role="img"
            aria-label={t.map}
          >
            <Field
              data={DATA}
              curve={CURVE}
              best={BEST}
              win={WIN}
              labels={{ w: t.axisW, b: t.axisB, bottom: t.bottom }}
            >
              {runs.map((item) => (
                <path
                  key={item.entry.id}
                  className="gd-race"
                  data-method={item.entry.id}
                  d={trailPath(item.run.trail, WIN)}
                />
              ))}
              {runs.map((item) => (
                <circle
                  key={item.entry.id}
                  className="gd-racer"
                  data-method={item.entry.id}
                  cx={px(item.run.p.w, WIN)}
                  cy={py(item.run.p.b, WIN)}
                  r={5}
                />
              ))}
            </Field>
          </svg>
        </figure>

        <p className="mtb-caption">{t.chart}</p>
        <LossDecayChart runs={runs} steps={steps} label={t.figureChart} />

        <p className="mtb-legend">
          {RACE.map((entry) => (
            <span key={entry.id} className="mtb-key gd-key" data-method={entry.id}>
              {entry[locale]}
            </span>
          ))}
        </p>
      </Stage>

      <Controls>
        <Slider
          id={`${ids}-rate`}
          label={t.rate}
          value={rate}
          display={rate.toFixed(3)}
          min={0.005}
          max={0.15}
          step={0.005}
          onChange={setRate}
        />
        <Slider
          id={`${ids}-steps`}
          label={t.steps}
          value={steps}
          display={String(steps)}
          min={10}
          max={300}
          step={10}
          onChange={setSteps}
        />
      </Controls>

      <Readout>
        <Cell label={t.leader} value={leader[locale]} tone="lead" />
        {runs.map((item) => (
          <Cell
            key={item.entry.id}
            label={item.entry[locale]}
            value={
              item.run.outcome === "diverged"
                ? "∞"
                : (loss(DATA, item.run.p) - FLOOR).toExponential(1)
            }
            tone={item.run.outcome === "diverged" ? "warn" : undefined}
            hint={item.entry.id === leader.id ? t.leader.toLowerCase() : undefined}
          />
        ))}
      </Readout>

      <Verdict>{verdict}</Verdict>
    </Board>
  );
}
