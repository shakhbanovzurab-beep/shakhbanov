/**
 * Математика градиентного спуска: шаг и геометрия графика. Ландшафты потерь —
 * в `gradient-descent-losses.ts`.
 *
 * Вынесена из компонента намеренно. Виджеты старого блога держали расчёт и
 * рисование в одном куске кода, и каждый следующий приходилось писать
 * целиком заново. Здесь уникальна только эта часть — оболочка с ползунками,
 * осями и подписями у всех графиков одна.
 */
import type { Loss } from "./gradient-descent-losses";

// --- Система координат ---------------------------------------------------
// Логический холст фиксирован, ширину подбирает SVG: у осей одинаковый
// масштаб по обеим сторонам, поэтому наклон касательной на картинке равен
// настоящему значению производной, а не растянут пропорциями контейнера.
export const VIEW_W = 800;
export const VIEW_H = 500;
export const X_MIN = -12;
export const X_MAX = 12;
export const Y_MIN = -3;
export const Y_MAX = 12;
const SCALE = VIEW_W / (X_MAX - X_MIN);

export const sx = (x: number): number => (x - X_MIN) * SCALE;
export const sy = (y: number): number => VIEW_H - (y - Y_MIN) * SCALE;

/** Координата с точностью до десятой: дальше её всё равно не видно, а путь кривой длинный. */
export const round = (value: number): number => Math.round(value * 10) / 10;

const AXIS_STEP = 2;
export const TICKS_X = Array.from(
  { length: (X_MAX - X_MIN) / AXIS_STEP + 1 },
  (_, i) => X_MIN + i * AXIS_STEP,
);
export const TICKS_Y = Array.from(
  { length: Math.floor((Y_MAX - Y_MIN) / AXIS_STEP) + 1 },
  (_, i) => Math.ceil(Y_MIN / AXIS_STEP) * AXIS_STEP + i * AXIS_STEP,
).filter((y) => y <= Y_MAX);

// --- Правила спуска ------------------------------------------------------
const CURVE_STEP = 0.05;
/** Кривая обрезается чуть за краем окна: без этого путь уносит на тысячи единиц вверх. */
const CURVE_MARGIN = 1;
const MAX_ITERATIONS = 5000;
/** Шаг меньше этого — точка встала, продолжать нечего. */
const SETTLED = 1e-6;
/** Слишком большой шаг разгоняет точку в бесконечность — это тоже результат, и его надо показать. */
const DIVERGED = 100;

/** Сколько положений хранится в следе. Дальше он всё равно ложится в одну точку. */
const TRAIL_LIMIT = 400;
/** Кружков на следе: рисовать все четыреста — лишние узлы в разметке без разницы на глаз. */
export const TRAIL_DOTS = 32;

export const clampY = (y: number): number =>
  Math.min(Math.max(y, Y_MIN - CURVE_MARGIN), Y_MAX + CURVE_MARGIN);

export function curvePath(loss: Loss): string {
  const points: string[] = [];
  for (let x = X_MIN; x <= X_MAX; x += CURVE_STEP) {
    points.push(`${points.length === 0 ? "M" : "L"}${round(sx(x))} ${round(sy(clampY(loss.f(x))))}`);
  }
  return points.join("");
}

/**
 * Локальные минимумы кривой — те самые «ямы», в которых спуск застревает.
 *
 * Ищутся по смене знака производной с минуса на плюс: до дна функция убывала,
 * после дна растёт. Способ грубый ровно настолько, насколько нужно картинке,
 * и одинаково работает на изломах вроде MAE, где производная прыгает.
 */
export function minima(loss: Loss): { x: number; y: number }[] {
  const found: { x: number; y: number }[] = [];
  let previous = loss.df(X_MIN);

  for (let x = X_MIN + CURVE_STEP; x <= X_MAX; x += CURVE_STEP) {
    const slope = loss.df(x);
    if (previous < 0 && slope >= 0) {
      // Минимум за краем окна рисовался бы прижатым к его границе — то есть
      // не там, где он на самом деле.
      const y = loss.f(x);
      if (y <= Y_MAX && y >= Y_MIN) found.push({ x, y });
    }
    previous = slope;
  }
  return found;
}

/**
 * Длина отрезка касательной в единицах графика.
 *
 * На крутом склоне короткий отрезок не вылезает за окно, на пологом длинный
 * заметен: иначе у самого минимума касательная схлопывается в точку ровно
 * тогда, когда важнее всего видеть, что наклон стал нулевым.
 */
export function tangentLength(gradient: number): number {
  const steep = Math.abs(gradient);
  if (steep > 5) return 0.8;
  if (steep < 0.1) return 4;
  return 2.5;
}

/** Почему спуск остановился: это и есть вывод опыта, а не служебная деталь. */
export type Outcome = "settled" | "diverged" | "limit";

export type Descent = {
  readonly b: number;
  readonly iteration: number;
  /** Пройденные положения: по ним видно, откуда точка пришла и как замедлялась. */
  readonly trail: readonly number[];
  readonly outcome: Outcome | null;
};

export function begin(b: number): Descent {
  return { b, iteration: 0, trail: [b], outcome: null };
}

/**
 * Один шаг спуска: против градиента, с длиной шага в скорость обучения.
 *
 * Возвращает следующее состояние вместе с причиной остановки, если она
 * настала. Функция чистая — на ней же держится кнопка «шаг», поэтому шаг
 * вручную и шаг в анимации не могут разойтись.
 */
export function advance(state: Descent, loss: Loss, rate: number): Descent {
  const next = state.b - rate * loss.df(state.b);
  const trail =
    state.trail.length >= TRAIL_LIMIT
      ? [...state.trail.slice(1), next]
      : [...state.trail, next];

  if (Math.abs(next) > DIVERGED) {
    return { ...state, b: next, iteration: state.iteration + 1, trail, outcome: "diverged" };
  }
  if (Math.abs(next - state.b) < SETTLED) {
    return { ...state, iteration: state.iteration + 1, outcome: "settled" };
  }
  if (state.iteration + 1 >= MAX_ITERATIONS) {
    return { b: next, iteration: state.iteration + 1, trail, outcome: "limit" };
  }
  return { b: next, iteration: state.iteration + 1, trail, outcome: null };
}

