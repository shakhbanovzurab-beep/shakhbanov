"use client";

import { useId, useMemo, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { batchGradient, curvature, loss, optimum, type Params, type Sample } from "../../../lib/gd";
import { advance, type Run, start } from "../../../lib/gd-steps";
import { cloud, shuffle } from "../../../lib/gd-random";
import { Board, Cell, Controls, Readout, Slider, Stage, Verdict } from "../parts";
import { Field } from "./Field";
import { px, py, trailPath, VIEW, type Window } from "./geometry";

/**
 * Полный батч, мини-батч и SGD при одинаковом бюджете вычислений.
 *
 * Обычное сравнение считает итерации, и оно бессмысленно: шаг по всей выборке
 * и шаг по одному примеру стоят разного. Здесь общая мерка — сколько раз
 * алгоритм посмотрел на пример данных, то есть настоящая работа. При равном
 * бюджете полный батч успевает сделать шестьдесят шагов там, где SGD делает
 * три тысячи шестьсот, и вопрос «шумный шаг или точный» превращается в
 * вопрос «много грубых или мало верных».
 *
 * Видно и обратную сторону, о которой в разборах молчат: у дна SGD не
 * останавливается. Шум градиента не исчезает оттого, что мы пришли, и точка
 * продолжает дрожать в окрестности, радиус которой задаёт скорость обучения.
 * Полный батч в этот момент стоит намертво.
 */

/**
 * Шестьдесят точек вокруг прямой `y = 3x + 5`.
 *
 * Признак центрирован намеренно: доска про шум градиента, и вытянутая чаша
 * подмешала бы к нему второй эффект, который разбирается отдельно.
 */
const DATA: readonly Sample[] = cloud(60, 3, 5, 2.2, -5, 5, 20260921);

const FROM: Params = { w: 0.2, b: 1.2 };
const WIN: Window = { minW: -0.5, maxW: 6.5, minB: 0.5, maxB: 7.5 };

const CURVE = curvature(DATA);
const BEST = optimum(DATA);
const FLOOR = loss(DATA, BEST);

type Mode = { readonly id: string; readonly size: number; readonly ru: string; readonly en: string };

const MODES: readonly Mode[] = [
  { id: "full", size: DATA.length, ru: `полный батч (${DATA.length})`, en: `full batch (${DATA.length})` },
  { id: "mini", size: 10, ru: "мини-батч (10)", en: "mini-batch (10)" },
  { id: "sgd", size: 1, ru: "SGD (1)", en: "SGD (1)" },
];

/**
 * Прогон с градиентом по части выборки.
 *
 * Выборка тасуется заново на каждом проходе, и это не украшение. С одной
 * перестановкой на весь прогон последовательность батчей становится
 * периодической, точка выходит на замкнутый цикл и застывает на нём: разрыв
 * до дна перестаёт меняться до десятого знака, сколько бюджета ни добавляй.
 * Выглядело бы это как «SGD упёрся», а на деле упёрлась перетасовка. Настоящие
 * реализации тасуют каждую эпоху по той же причине.
 *
 * Зерно перестановки считается от номера прохода, а не берётся из `Math.random`:
 * доску рисует сервер, а оживляет браузер, и разошедшийся порядок примеров дал
 * бы две разные картинки.
 */
function ride(size: number, rate: number, budget: number): { run: Run; gap: number } {
  const steps = Math.floor(budget / size);
  let run = start(FROM);
  let order = shuffle(DATA.length, 4242);
  let cursor = 0;
  let epoch = 0;
  for (let i = 0; i < steps && run.outcome === null; i += 1) {
    if (cursor + size > DATA.length) {
      epoch += 1;
      order = shuffle(DATA.length, 4242 + epoch);
      cursor = 0;
    }
    run = advance(DATA, run, "plain", rate, batchGradient(DATA, order, cursor, size, run.p));
    cursor += size;
  }
  return { run, gap: tail(run.trail) };
}

/**
 * Средний разрыв до дна на последней пятой части прогона.
 *
 * Именно средний, и это не сглаживание ради красоты. У шумного градиента
 * точка не стоит, а мечется: снимок последнего положения показал бы, где её
 * застали, а не куда она пришла, и одно и то же правило выдавало бы то 0.06,
 * то 15. Среднее по хвосту — это радиус облачка, в котором точка живёт, то
 * есть ровно та величина, о которой доска и говорит.
 */
function tail(trail: readonly Params[]): number {
  const from = Math.max(0, trail.length - Math.max(1, Math.floor(trail.length / 5)));
  let sum = 0;
  let count = 0;
  for (let i = from; i < trail.length; i += 1) {
    sum += loss(DATA, trail[i]) - FLOOR;
    count += 1;
  }
  return count === 0 ? Number.NaN : sum / count;
}

const TEXT = {
  ru: {
    budget: "Бюджет: просмотров примеров",
    rate: "Скорость обучения (η)",
    axisW: "w — наклон прямой",
    axisB: "b — смещение прямой",
    bottom: "дно чаши",
    map: "Три траектории при одном и том же бюджете",
    steps: "шагов",
    gap: "потери выше дна",
      figure: "Траектории полного батча, мини-батча и SGD на карте потерь",
    verdictEarly:
      "Бюджета мало, и полный батч не успел почти ничего: работы хватило на считанные шаги, и он всё ещё далеко. Мини-батч за те же просмотры сделал их в шесть раз больше и подошёл на порядок ближе. Вот и весь довод в пользу дроблёного градиента: он не точнее, он дешевле, и на одной и той же работе шагов выходит несравнимо больше.",
    verdictMid:
      "Бюджета хватает всем, и вопрос смещается с «кто дальше» на «как шёл». След полного батча гладкий: градиент честный, направление не дёргается. След мини-батча слегка виляет, след SGD — мохнатый клубок: каждый его шаг посчитан по одному примеру и тянет в свою сторону. В среднем направление верное, отдельный шаг — как повезёт.",
    verdictLate:
      "Теперь видно то, о чём обычно молчат. Полный батч у дна встал ровно в нём: градиент погас, шаг стал нулевым, разрыв — ноль. Мини-батч и SGD не встали и не встанут — шум градиента не исчезает оттого, что мы пришли, и точка живёт в облачке вокруг минимума. Радиус облачка тем больше, чем меньше батч и чем крупнее шаг: подвиньте η вдвое и посмотрите на разрыв — он меняется примерно вчетверо. Отсюда и расписания скорости обучения; а у самого правого края ползунка SGD и вовсе улетает при том же η, на котором полный батч спокойно сходится.",
  },
  en: {
    budget: "Budget: example views",
    rate: "Learning rate (η)",
    axisW: "w — slope of the line",
    axisB: "b — intercept of the line",
    bottom: "bottom of the bowl",
    map: "Three paths on one and the same budget",
    steps: "steps",
    gap: "loss above the bottom",
      figure: "Paths of full batch, mini-batch and SGD on the loss map",
    verdictEarly:
      "The budget is small and the full batch has managed almost nothing: its work covered a handful of steps and it is still far away. The mini-batch made six times as many on the same views and came an order of magnitude closer. That is the whole argument for a split gradient: it is not more accurate, it is cheaper, and the same work buys incomparably more steps.",
    verdictMid:
      "The budget is enough for everyone, and the question moves from «who got further» to «how it went». The full-batch trail is smooth: the gradient is honest, the direction does not twitch. The mini-batch trail wobbles a little, the SGD trail is a shaggy tangle — every one of its steps is computed from a single example and pulls its own way. On average the direction is right, an individual step is luck.",
    verdictLate:
      "Now what is usually left unsaid becomes visible. The full batch stopped exactly at the bottom: the gradient died out, the step went to zero, the gap is nil. The mini-batch and SGD did not stop and will not — the gradient noise does not vanish because we arrived, and the point lives in a little cloud around the minimum. That cloud is wider the smaller the batch and the larger the step: move η by a factor of two and watch the gap change by about four. Hence the learning-rate schedules; and at the very right of the slider SGD flies off at the same η on which the full batch converges calmly.",
  },
} as const;

/** Разметка бюджета: кратно полной выборке, чтобы полный батч делал целые шаги. */
const BUDGET_MIN = DATA.length * 2;
const BUDGET_MAX = DATA.length * 120;

export function BatchBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [budget, setBudget] = useState(DATA.length * 10);
  const [rate, setRate] = useState(0.04);

  const runs = useMemo(
    () =>
      MODES.map((mode) => ({ mode, ...ride(mode.size, rate, budget) })),
    [rate, budget],
  );

  // Пороги сняты с измерений, а не выбраны на глаз. Разрыв до дна по проходам
  // выборки: полный батч 11.8 → 5.7 → 3.2 → 1.3 → 0.34 → 0.04 → 0.000 на
  // 2, 6, 10, 16, 25, 40 и 90 проходах, мини-батч всё это время держится
  // около 0.2. Догоняет полный батч только к двадцать пятому проходу, а в
  // дно садится к сороковому — там и проходят обе границы.
  const verdict =
    budget < DATA.length * 20
      ? t.verdictEarly
      : budget <= DATA.length * 40
        ? t.verdictMid
        : t.verdictLate;

  return (
    <Board>
      <Stage>
        <p className="mtb-caption">{t.map}</p>
        <figure className="mtb-plot gd-map">
          <svg
            viewBox={`0 0 ${VIEW} ${VIEW}`}
            preserveAspectRatio="xMidYMid meet"
            role="img"
            aria-label={t.figure}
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
                  key={item.mode.id}
                  className="gd-race"
                  data-method={item.mode.id}
                  d={trailPath(item.run.trail, WIN)}
                />
              ))}
              {runs.map((item) => (
                <circle
                  key={item.mode.id}
                  className="gd-racer"
                  data-method={item.mode.id}
                  cx={px(item.run.p.w, WIN)}
                  cy={py(item.run.p.b, WIN)}
                  r={5}
                />
              ))}
            </Field>
          </svg>
        </figure>
        <p className="mtb-legend">
          {MODES.map((mode) => (
            <span key={mode.id} className="mtb-key gd-key" data-method={mode.id}>
              {mode[locale]}
            </span>
          ))}
        </p>
      </Stage>

      <Controls>
        <Slider
          id={`${ids}-budget`}
          label={t.budget}
          value={budget}
          display={budget.toLocaleString(locale)}
          min={BUDGET_MIN}
          max={BUDGET_MAX}
          step={DATA.length}
          onChange={setBudget}
        />
        <Slider
          id={`${ids}-rate`}
          label={t.rate}
          value={rate}
          display={rate.toFixed(3)}
          min={0.005}
          max={0.09}
          step={0.005}
          onChange={setRate}
        />
      </Controls>

      <Readout>
        {runs.map((item) => (
          <Cell
            key={item.mode.id}
            label={item.mode[locale]}
            value={`${item.run.step} ${t.steps}`}
            hint={`${t.gap}: ${
              item.run.outcome === "diverged" ? "∞" : Math.max(item.gap, 0).toFixed(4)
            }`}
            tone={item.mode.id === "sgd" ? "lead" : undefined}
          />
        ))}
      </Readout>

      <Verdict>{verdict}</Verdict>
    </Board>
  );
}
