/** Метрики регрессии и подгонка прямой методами наименьших квадратов и наименьших модулей. */

/** Наблюдение: что было на самом деле и что предсказала модель. */
export type Pair = { readonly y: number; readonly hat: number };

export type RegressionScores = {
  readonly mae: number | null;
  readonly mse: number | null;
  readonly rmse: number | null;
  readonly medae: number | null;
  readonly bias: number | null;
  readonly r2: number | null;
  readonly mape: number | null;
  readonly smape: number | null;
  readonly wape: number | null;
  readonly rmsle: number | null;
};

/** Медиана: сортирует копию, исходный массив не трогает. */
function median(values: readonly number[]): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const middle = sorted.length >> 1;
  return sorted.length % 2 === 1 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

/**
 * Метрики регрессии по набору пар «факт — прогноз».
 *
 * Про `null` у процентных метрик: MAPE не определена, если хоть один факт
 * равен нулю, а RMSLE — если хоть одно из значений отрицательно. Подставить
 * туда маленькую константу и посчитать «почти то же самое» нельзя: результат
 * зависел бы от выбранной константы сильнее, чем от качества прогноза.
 */
export function regress(pairs: readonly Pair[]): RegressionScores {
  const empty = {
    mae: null,
    mse: null,
    rmse: null,
    medae: null,
    bias: null,
    r2: null,
    mape: null,
    smape: null,
    wape: null,
    rmsle: null,
  };
  if (pairs.length === 0) return empty;

  const errors: number[] = [];
  let absolute = 0;
  let squared = 0;
  let signed = 0;
  let actual = 0;
  let percentage = 0;
  let symmetric = 0;
  let logSquared = 0;
  let mapeDefined = true;
  let rmsleDefined = true;
  let smapeDefined = true;

  for (const { y, hat } of pairs) {
    const error = y - hat;
    errors.push(Math.abs(error));
    absolute += Math.abs(error);
    squared += error * error;
    signed += error;
    actual += Math.abs(y);

    if (y === 0) mapeDefined = false;
    else percentage += Math.abs(error) / Math.abs(y);

    const scale = Math.abs(y) + Math.abs(hat);
    if (scale === 0) smapeDefined = false;
    else symmetric += (2 * Math.abs(error)) / scale;

    if (y < 0 || hat < 0) rmsleDefined = false;
    else logSquared += (Math.log1p(y) - Math.log1p(hat)) ** 2;
  }

  const n = pairs.length;
  const mean = pairs.reduce((sum, pair) => sum + pair.y, 0) / n;
  const variance = pairs.reduce((sum, pair) => sum + (pair.y - mean) ** 2, 0);

  return {
    mae: absolute / n,
    mse: squared / n,
    rmse: Math.sqrt(squared / n),
    medae: median(errors),
    bias: signed / n,
    // R² не определён при нулевой дисперсии факта: сравнивать модель не с чем,
    // среднее и так объясняет все значения, а знаменатель обращается в ноль.
    r2: variance === 0 ? null : 1 - squared / variance,
    mape: mapeDefined ? (percentage / n) * 100 : null,
    smape: smapeDefined ? (symmetric / n) * 100 : null,
    wape: actual === 0 ? null : (absolute / actual) * 100,
    rmsle: rmsleDefined ? Math.sqrt(logSquared / n) : null,
  };
}

/** Точка наблюдения: признак и целевое значение. */
export type Point = { readonly x: number; readonly y: number };

/** Прямая вида y = slope·x + intercept. */
export type Line = { readonly slope: number; readonly intercept: number };

/** Значение прямой в точке. */
export function at(line: Line, x: number): number {
  return line.slope * x + line.intercept;
}

/**
 * Метод наименьших квадратов: прямая, минимизирующая MSE.
 *
 * Закрытая формула, та самая, что стоит за `LinearRegression`. Прямая
 * проходит через среднее облака и тянется за каждым наблюдением с весом,
 * пропорциональным его отклонению, — отсюда и чувствительность к выбросу.
 */
export function fitLeastSquares(points: readonly Point[]): Line | null {
  const n = points.length;
  if (n < 2) return null;
  let sx = 0;
  let sy = 0;
  for (const p of points) {
    sx += p.x;
    sy += p.y;
  }
  const mx = sx / n;
  const my = sy / n;
  let covariance = 0;
  let variance = 0;
  for (const p of points) {
    covariance += (p.x - mx) * (p.y - my);
    variance += (p.x - mx) ** 2;
  }
  if (variance === 0) return null;
  const slope = covariance / variance;
  return { slope, intercept: my - slope * mx };
}

/** Число кандидатов наклона на каждом круге поиска прямой под MAE. */
const LAD_CANDIDATES = 120;
/** Сколько раз сужается окно поиска. Четыре круга дают наклон до 1e-4. */
const LAD_ROUNDS = 4;

/**
 * Метод наименьших модулей: прямая, минимизирующая MAE.
 *
 * Закрытой формулы у неё нет, поэтому наклон ищется сужающимся перебором, а
 * сдвиг при каждом наклоне берётся медианой остатков — при фиксированном
 * наклоне это и есть точный минимум суммы модулей. Перебор считает 480 прямых
 * по десятку точек: на ползунке это незаметно, а результат отличается от
 * точного меньше, чем на толщину линии.
 *
 * Прямая нужна не сама по себе, а чтобы показать разницу: МНК тянется за
 * выбросом, МНМ его игнорирует. Выбор функции потерь — это выбор того, какую
 * статистику предсказывает модель: квадрат даёт условное среднее, модуль —
 * условную медиану.
 */
export function fitLeastAbsolute(points: readonly Point[]): Line | null {
  const start = fitLeastSquares(points);
  if (start === null) return null;

  const cost = (slope: number): { line: Line; value: number } => {
    const residuals = points.map((p) => p.y - slope * p.x);
    const intercept = median(residuals) ?? 0;
    let total = 0;
    for (const residual of residuals) total += Math.abs(residual - intercept);
    return { line: { slope, intercept }, value: total };
  };

  let best = cost(start.slope);
  let centre = start.slope;
  let span = Math.max(Math.abs(start.slope), 1) * 2;

  for (let round = 0; round < LAD_ROUNDS; round += 1) {
    for (let i = 0; i <= LAD_CANDIDATES; i += 1) {
      const slope = centre - span + (2 * span * i) / LAD_CANDIDATES;
      const candidate = cost(slope);
      if (candidate.value < best.value) best = candidate;
    }
    centre = best.line.slope;
    span /= LAD_CANDIDATES / 4;
  }
  return best.line;
}
