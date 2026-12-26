/**
 * Градиентный спуск по двум параметрам линейной модели.
 *
 * Выборка здесь не декорация. У средней квадратичной ошибки линейной модели
 * матрица вторых производных постоянна — не зависит от того, где мы стоим, —
 * а значит, ландшафт потерь является точной параболоидной чашей, её линии
 * уровня являются точными эллипсами, а порог устойчивости шага выписывается
 * формулой, а не подбирается. Всё, что доски показывают картинкой, здесь
 * считается в замкнутом виде, и в статье те же числа получаются запускаемым
 * кодом.
 *
 * Отсюда и выбор рисовать линии уровня по собственным векторам, а не обходом
 * сетки: сетка дала бы ломаные приближения там, где есть точный ответ.
 */

export type Sample = { readonly x: number; readonly y: number };

/** Точка ландшафта: наклон и смещение прямой. Она же — вектор градиента. */
export type Params = { readonly w: number; readonly b: number };

export function loss(data: readonly Sample[], p: Params): number {
  let total = 0;
  for (const point of data) {
    const error = p.w * point.x + p.b - point.y;
    total += error * error;
  }
  return total / data.length;
}

export function gradient(data: readonly Sample[], p: Params): Params {
  let byW = 0;
  let byB = 0;
  for (const point of data) {
    const error = p.w * point.x + p.b - point.y;
    byW += error * point.x;
    byB += error;
  }
  const scale = 2 / data.length;
  return { w: byW * scale, b: byB * scale };
}

/**
 * Градиент по части выборки — тот самый мини-батч.
 *
 * Индексы приходят снаружи: доска показывает не «случайность вообще», а
 * конкретную перетасовку, одинаковую на сервере и в браузере.
 */
export function batchGradient(
  data: readonly Sample[],
  order: readonly number[],
  from: number,
  size: number,
  p: Params,
): Params {
  let byW = 0;
  let byB = 0;
  const taken = Math.min(size, order.length);
  for (let i = 0; i < taken; i += 1) {
    const point = data[order[(from + i) % order.length]];
    const error = p.w * point.x + p.b - point.y;
    byW += error * point.x;
    byB += error;
  }
  const scale = 2 / taken;
  return { w: byW * scale, b: byB * scale };
}

export function norm(p: Params): number {
  return Math.hypot(p.w, p.b);
}

// --- Форма ландшафта ------------------------------------------------------

/**
 * Кривизна чаши: матрица вторых производных и всё, что из неё следует.
 *
 * `big` и `small` — собственные числа: кривизна поперёк ложбины и вдоль неё.
 * `kappa` — их отношение, число обусловленности; оно и есть мера вытянутости.
 * `limit` — порог устойчивости шага: при `rate` больше него спуск расходится
 * при любой начальной точке, и это не эмпирика, а следствие формулы.
 */
export type Curvature = {
  readonly a: number;
  readonly c: number;
  readonly d: number;
  readonly big: number;
  readonly small: number;
  readonly kappa: number;
  readonly limit: number;
  /** Собственный вектор при `big`: направление поперёк ложбины, самый крутой склон. */
  readonly major: Params;
  /** Собственный вектор при `small`: дно ложбины, самый пологий склон. */
  readonly minor: Params;
};

function unit(p: Params): Params {
  const length = norm(p);
  return length === 0 ? { w: 1, b: 0 } : { w: p.w / length, b: p.b / length };
}

export function curvature(data: readonly Sample[]): Curvature {
  const n = data.length;
  let sumX = 0;
  let sumXX = 0;
  for (const point of data) {
    sumX += point.x;
    sumXX += point.x * point.x;
  }

  // H = [[a, c], [c, d]] — вторые производные MSE линейной модели.
  const a = (2 / n) * sumXX;
  const c = (2 / n) * sumX;
  const d = 2;

  const mid = (a + d) / 2;
  const gap = Math.hypot((a - d) / 2, c);
  const big = mid + gap;
  const small = mid - gap;

  // Собственный вектор при λ — это (c, λ − a); при c = 0 матрица уже
  // диагональна, и осями служат сами координаты.
  const major =
    c === 0 ? (a >= d ? { w: 1, b: 0 } : { w: 0, b: 1 }) : unit({ w: c, b: big - a });

  return {
    a,
    c,
    d,
    big,
    small,
    kappa: small <= 0 ? Number.POSITIVE_INFINITY : big / small,
    limit: 2 / big,
    major,
    minor: { w: -major.b, b: major.w },
  };
}

/** Дно чаши: решение методом наименьших квадратов, посчитанное напрямую. */
export function optimum(data: readonly Sample[]): Params {
  const n = data.length;
  let sumX = 0;
  let sumY = 0;
  let sumXX = 0;
  let sumXY = 0;
  for (const point of data) {
    sumX += point.x;
    sumY += point.y;
    sumXX += point.x * point.x;
    sumXY += point.x * point.y;
  }
  const den = n * sumXX - sumX * sumX;
  if (den === 0) return { w: 0, b: sumY / n };
  return { w: (n * sumXY - sumX * sumY) / den, b: (sumY * sumXX - sumX * sumXY) / den };
}

/**
 * Линия уровня «потери выше минимума ровно на `delta`».
 *
 * Считается точно: в собственных координатах чаша распадается на два
 * независимых параболических слагаемых, и уровень задаётся эллипсом с
 * полуосями √(2δ/λ). Обходить сетку значений было бы и медленнее, и грубее.
 */
export function ring(
  curve: Curvature,
  centre: Params,
  delta: number,
  count: number,
): Params[] {
  const along = Math.sqrt((2 * delta) / curve.big);
  const across = Math.sqrt((2 * delta) / curve.small);
  const points: Params[] = [];
  for (let i = 0; i <= count; i += 1) {
    const angle = (2 * Math.PI * i) / count;
    const u = along * Math.cos(angle);
    const v = across * Math.sin(angle);
    points.push({
      w: centre.w + u * curve.major.w + v * curve.minor.w,
      b: centre.b + u * curve.major.b + v * curve.minor.b,
    });
  }
  return points;
}
