/** Правила шага градиентного спуска по двум параметрам: обычный спуск, Momentum, Nesterov, RMSprop и Adam, по шагу и забегом. */

import { gradient, norm, type Params, type Sample } from "./gd";

export type Method = "plain" | "momentum" | "nesterov" | "rmsprop" | "adam";

/** Коэффициент инерции у Momentum и Nesterov — тот самый γ = 0.9 из статей. */
const INERTIA = 0.9;
/** Забывание квадратов у RMSprop. */
const DECAY = 0.9;
const BETA1 = 0.9;
const BETA2 = 0.999;
/** Защита от деления на ноль в адаптивных правилах. */
const EPSILON = 1e-8;

/** Дальше этого от дна чаши считаем, что спуск улетел: рисовать там нечего. */
const RUNAWAY = 1e6;
/** Градиент меньше этого — точка встала. */
const STILL = 1e-9;

export type Outcome = "settled" | "diverged";

export type Run = {
  readonly p: Params;
  /** Накопленный импульс: у Momentum и Nesterov это скорость, у Adam — первый момент. */
  readonly velocity: Params;
  /** Накопленные квадраты градиента: знаменатель адаптивных правил. */
  readonly square: Params;
  readonly step: number;
  readonly trail: readonly Params[];
  readonly outcome: Outcome | null;
};

export function start(p: Params): Run {
  return { p, velocity: { w: 0, b: 0 }, square: { w: 0, b: 0 }, step: 0, trail: [p], outcome: null };
}

/** Сколько положений держит след. Дальше он ложится в одну точку. */
const TRAIL_LIMIT = 600;

function settle(run: Run, next: Params, velocity: Params, square: Params): Run {
  const step = run.step + 1;
  if (!Number.isFinite(next.w) || !Number.isFinite(next.b) || norm(next) > RUNAWAY) {
    return { ...run, step, outcome: "diverged" };
  }
  const trail =
    run.trail.length >= TRAIL_LIMIT ? [...run.trail.slice(1), next] : [...run.trail, next];
  return { p: next, velocity, square, step, trail, outcome: null };
}

/**
 * Один шаг выбранного правила.
 *
 * Функция чистая, и это не стиль ради стиля: на ней держатся и кнопка «шаг»,
 * и кадр анимации, и разгон траектории заранее. Разойтись они не могут,
 * потому что считает их один и тот же код.
 */
export function advance(
  data: readonly Sample[],
  run: Run,
  method: Method,
  rate: number,
  override?: Params,
): Run {
  if (run.outcome !== null) return run;

  // Nesterov берёт наклон не там, где стоит, а там, куда его вынесет
  // инерция: поправка считается уже с учётом собственного разгона.
  const at =
    method === "nesterov"
      ? { w: run.p.w - INERTIA * run.velocity.w, b: run.p.b - INERTIA * run.velocity.b }
      : run.p;
  const g = override ?? gradient(data, at);

  if (norm(g) < STILL) return { ...run, step: run.step + 1, outcome: "settled" };

  if (method === "plain") {
    return settle(
      run,
      { w: run.p.w - rate * g.w, b: run.p.b - rate * g.b },
      run.velocity,
      run.square,
    );
  }

  if (method === "momentum" || method === "nesterov") {
    const velocity = {
      w: INERTIA * run.velocity.w + rate * g.w,
      b: INERTIA * run.velocity.b + rate * g.b,
    };
    return settle(run, { w: run.p.w - velocity.w, b: run.p.b - velocity.b }, velocity, run.square);
  }

  if (method === "rmsprop") {
    const square = {
      w: DECAY * run.square.w + (1 - DECAY) * g.w * g.w,
      b: DECAY * run.square.b + (1 - DECAY) * g.b * g.b,
    };
    return settle(
      run,
      {
        w: run.p.w - (rate * g.w) / (Math.sqrt(square.w) + EPSILON),
        b: run.p.b - (rate * g.b) / (Math.sqrt(square.b) + EPSILON),
      },
      run.velocity,
      square,
    );
  }

  const velocity = {
    w: BETA1 * run.velocity.w + (1 - BETA1) * g.w,
    b: BETA1 * run.velocity.b + (1 - BETA1) * g.b,
  };
  const square = {
    w: BETA2 * run.square.w + (1 - BETA2) * g.w * g.w,
    b: BETA2 * run.square.b + (1 - BETA2) * g.b * g.b,
  };
  // Поправка на разгон: первые шаги моменты стартуют с нуля и занижены,
  // делить на (1 − βᵗ) нужно именно поэтому, а не «для стабильности».
  const t = run.step + 1;
  const fixM = 1 - BETA1 ** t;
  const fixV = 1 - BETA2 ** t;
  return settle(
    run,
    {
      w: run.p.w - (rate * (velocity.w / fixM)) / (Math.sqrt(square.w / fixV) + EPSILON),
      b: run.p.b - (rate * (velocity.b / fixM)) / (Math.sqrt(square.b / fixV) + EPSILON),
    },
    velocity,
    square,
  );
}

/** Готовая траектория на заданное число шагов: то же правило, свёрнутое циклом. */
export function trajectory(
  data: readonly Sample[],
  from: Params,
  method: Method,
  rate: number,
  steps: number,
): Run {
  let run = start(from);
  for (let i = 0; i < steps && run.outcome === null; i += 1) {
    run = advance(data, run, method, rate);
  }
  return run;
}
