/**
 * Метод k ближайших соседей для интерактивных блоков статьи.
 *
 * Считает здесь, а не в компоненте, по той же причине, что и метрики: три
 * доски делят один поиск соседей и одно голосование, и две реализации
 * разошлись бы на первой правке. Плюс к тому у k-NN почти всё содержание —
 * в арифметике расстояний, и её надо было проверить тестами, а не глазами.
 */

/** Наблюдение на плоскости: два признака и метка класса. */
export type Sample = { readonly x: number; readonly y: number; readonly label: number };

/** Точка без метки — та, которую классифицируют. */
export type Query = { readonly x: number; readonly y: number };

/** Чем мерить близость. */
export type Metric = "euclidean" | "manhattan" | "chebyshev";

/** Как учитывать соседей: поровну или с весом по расстоянию. */
export type Weighting = "uniform" | "distance";

/**
 * Расстояние между точками.
 *
 * Три записи одного и того же обхода координат: Минковский при p = 2, 1 и ∞.
 * Отдельными ветками, а не общей формулой с параметром: возведение в степень
 * и корень ради p = 1 считаются впустую, а доска пересчитывает расстояния до
 * каждой точки на каждое движение ползунка.
 */
export function distance(a: Query, b: Query, metric: Metric): number {
  const dx = Math.abs(a.x - b.x);
  const dy = Math.abs(a.y - b.y);
  if (metric === "manhattan") return dx + dy;
  if (metric === "chebyshev") return Math.max(dx, dy);
  return Math.hypot(dx, dy);
}

/** Сосед: кто, на каком расстоянии и каким по счёту оказался. */
export type Neighbour = {
  readonly index: number;
  readonly sample: Sample;
  readonly distance: number;
};

/**
 * k ближайших к точке объектов обучающей выборки.
 *
 * Полный перебор — ровно то, что делает k-NN без индексов: N расстояний на
 * каждый запрос. На двух сотнях точек это незаметно, а на миллионе — причина,
 * по которой существуют KD-дерево и приблизительный поиск.
 *
 * Совпадающие расстояния разрешаются по номеру объекта. Произвольный порядок
 * здесь означал бы, что предсказание зависит от того, как выборка легла в
 * память, — а читателю доски это выглядело бы как случайное мигание ответа.
 */
export function neighbours(
  data: readonly Sample[],
  query: Query,
  k: number,
  metric: Metric,
): Neighbour[] {
  const scored = data.map((sample, index) => ({
    index,
    sample,
    distance: distance(query, sample, metric),
  }));
  scored.sort((a, b) => a.distance - b.distance || a.index - b.index);
  return scored.slice(0, Math.max(0, Math.min(k, scored.length)));
}

/**
 * Вес соседа.
 *
 * `distance` — обратное расстояние, как `weights="distance"` у sklearn.
 * Совпадение с объектом выборки даёт нулевое расстояние и бесконечный вес;
 * там ответ обязан совпасть с меткой этого объекта, и подрезка у нуля
 * оставляет ровно это поведение, не превращая вес в NaN.
 */
export function weightOf(neighbour: Neighbour, weighting: Weighting): number {
  if (weighting === "uniform") return 1;
  return neighbour.distance === 0 ? Number.POSITIVE_INFINITY : 1 / neighbour.distance;
}

/** Исход голосования: сколько весов набрал каждый класс и кто победил. */
export type Vote = {
  readonly scores: ReadonlyMap<number, number>;
  readonly winner: number | null;
  /** Классы, набравшие тот же вес, что и победитель. Больше одного — ничья. */
  readonly tied: readonly number[];
};

/**
 * Голосование соседей.
 *
 * Ничья возможна и не является поломкой: при чётном k и двух классах она
 * встречается регулярно. Победитель в ней выбирается по меньшей метке —
 * детерминированно и произвольно одновременно, — а сам факт ничьей
 * возвращается отдельно, чтобы доска могла о ней сказать. Молчаливое
 * разрешение ничьи — то место, где предсказание перестаёт быть объяснимым.
 */
export function vote(list: readonly Neighbour[], weighting: Weighting): Vote {
  const scores = new Map<number, number>();
  for (const neighbour of list) {
    const weight = weightOf(neighbour, weighting);
    scores.set(neighbour.sample.label, (scores.get(neighbour.sample.label) ?? 0) + weight);
  }
  if (scores.size === 0) return { scores, winner: null, tied: [] };

  const best = Math.max(...scores.values());
  const tied: number[] = [];
  for (const [label, value] of scores) {
    if (value === best) tied.push(label);
  }
  tied.sort((a, b) => a - b);
  return { scores, winner: tied[0], tied };
}

/** Предсказание классификатора одним числом. */
export function classify(
  data: readonly Sample[],
  query: Query,
  k: number,
  metric: Metric,
  weighting: Weighting,
): number | null {
  return vote(neighbours(data, query, k, metric), weighting).winner;
}

/**
 * Предсказание регрессии: среднее меток соседей, взвешенное или простое.
 *
 * Метки здесь — числа отклика, а не номера классов. Формула Надарая —
 * Ватсона с ядром обратного расстояния: тот же вес, что и при голосовании.
 */
export function regress(
  data: readonly Sample[],
  query: Query,
  k: number,
  metric: Metric,
  weighting: Weighting,
): number | null {
  const list = neighbours(data, query, k, metric);
  if (list.length === 0) return null;

  // Совпадение с объектом выборки: бесконечный вес перебивает всё остальное,
  // и ответ обязан быть его значением. Через сумму это дало бы ∞/∞ = NaN.
  const exact = list.filter((item) => item.distance === 0);
  if (weighting === "distance" && exact.length > 0) {
    return exact.reduce((sum, item) => sum + item.sample.label, 0) / exact.length;
  }

  let total = 0;
  let mass = 0;
  for (const item of list) {
    const weight = weightOf(item, weighting);
    total += weight * item.sample.label;
    mass += weight;
  }
  return mass === 0 ? null : total / mass;
}

// --- Граница решения ------------------------------------------------------

/** Прямоугольник, в котором рисуется доска. */
export type Bounds = {
  readonly minX: number;
  readonly maxX: number;
  readonly minY: number;
  readonly maxY: number;
};

/**
 * Карта предсказаний по сетке — та самая граница классов.
 *
 * Возвращает метку для каждой ячейки построчно, снизу вверх. Именно на ней
 * видно главное свойство k-NN: при k = 1 граница обрастает островками вокруг
 * отдельных точек, при большом k — разглаживается до прямой и начинает
 * отрезать целые куски своего класса.
 */
export function boundary(
  data: readonly Sample[],
  bounds: Bounds,
  k: number,
  metric: Metric,
  weighting: Weighting,
  resolution: number,
): number[][] {
  const rows: number[][] = [];
  const stepX = (bounds.maxX - bounds.minX) / resolution;
  const stepY = (bounds.maxY - bounds.minY) / resolution;

  for (let row = 0; row < resolution; row += 1) {
    const cells: number[] = [];
    const y = bounds.minY + (row + 0.5) * stepY;
    for (let column = 0; column < resolution; column += 1) {
      const x = bounds.minX + (column + 0.5) * stepX;
      cells.push(classify(data, { x, y }, k, metric, weighting) ?? -1);
    }
    rows.push(cells);
  }
  return rows;
}

// --- Масштаб признаков ----------------------------------------------------

/** Среднее и разброс признака: то, чем стандартизуют. */
export type Moments = { readonly mean: number; readonly deviation: number };

/** Среднее и стандартное отклонение по одной координате. */
export function moments(values: readonly number[]): Moments {
  if (values.length === 0) return { mean: 0, deviation: 1 };
  const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
  const variance =
    values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / values.length;
  // Нулевой разброс: признак постоянный, делить на него нельзя, а вычесть
  // среднее — можно. Единица оставляет столбец нулей, а не NaN.
  return { mean, deviation: variance === 0 ? 1 : Math.sqrt(variance) };
}

/**
 * Стандартизация выборки: каждый признак к нулевому среднему и единичному
 * разбросу.
 *
 * То, без чего k-NN не работает, и то, о чём молчит большинство разборов.
 * Расстояние складывает разности по всем признакам как есть, поэтому признак
 * в рублях перевешивает признак в годах просто масштабом шкалы, а не
 * содержанием.
 */
export function standardize(data: readonly Sample[]): {
  readonly data: Sample[];
  readonly x: Moments;
  readonly y: Moments;
} {
  const x = moments(data.map((sample) => sample.x));
  const y = moments(data.map((sample) => sample.y));
  return {
    data: data.map((sample) => ({
      x: (sample.x - x.mean) / x.deviation,
      y: (sample.y - y.mean) / y.deviation,
      label: sample.label,
    })),
    x,
    y,
  };
}

// --- Проклятие размерности ------------------------------------------------

/** Генератор псевдослучайных чисел mulberry32: одно зерно — одна выборка. */
function rng(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Во что превращается близость с ростом числа признаков. */
export type Contrast = {
  readonly dimension: number;
  readonly nearest: number;
  readonly farthest: number;
  /** (дальний − ближний) / ближний. Стремление к нулю и есть проклятие. */
  readonly contrast: number;
};

/**
 * Контраст расстояний в кубе размерности d.
 *
 * Берёт равномерные точки в [0,1]^d, меряет от одной из них расстояния до
 * остальных и возвращает отношение разброса к ближайшему. В двух измерениях
 * ближайший сосед вдесятеро ближе дальнего; к сотне признаков разница тает,
 * и «ближайший» перестаёт значить «похожий» — при том, что формула k-NN
 * остаётся прежней и никакой ошибки не сообщает.
 */
export function contrast(dimension: number, size: number, seed: number): Contrast {
  const next = rng(seed + dimension * 7919);
  const point = () => Array.from({ length: dimension }, next);

  const origin = point();
  let nearest = Number.POSITIVE_INFINITY;
  let farthest = 0;

  for (let i = 0; i < size; i += 1) {
    const other = point();
    let sum = 0;
    for (let axis = 0; axis < dimension; axis += 1) sum += (origin[axis] - other[axis]) ** 2;
    const value = Math.sqrt(sum);
    if (value < nearest) nearest = value;
    if (value > farthest) farthest = value;
  }

  return {
    dimension,
    nearest,
    farthest,
    contrast: nearest === 0 ? Number.POSITIVE_INFINITY : (farthest - nearest) / nearest,
  };
}

/** Число для показа: прочерк вместо неопределённого значения. */
export function show(value: number | null, digits = 2): string {
  return value === null || !Number.isFinite(value) ? "—" : value.toFixed(digits);
}
