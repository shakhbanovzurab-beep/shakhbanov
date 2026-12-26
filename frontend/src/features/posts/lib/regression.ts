/**
 * Линейная регрессия по нескольким признакам: решение, форма задачи и гребень.
 *
 * Одномерная прямая, метод наименьших квадратов и метод наименьших модулей
 * уже есть в `metrics.ts` и берутся оттуда. Здесь — то, чего для одной прямой
 * не требуется: матричное решение, обусловленность и гребневая регуляризация.
 *
 * Считается всё на матрицах два на два и три на три, поэтому обходимся без
 * библиотеки линейной алгебры: разложение Холецкого в десять строк честнее
 * тянуть в браузер, чем полновесный пакет ради одной формулы.
 */

/** Наблюдение: значения признаков и отклик. Столбец единиц добавляет решатель. */
export type Row = { readonly x: readonly number[]; readonly y: number };

/** Решение: свободный член первым, дальше коэффициенты признаков. */
export type Fit = {
  readonly beta: readonly number[];
  readonly residuals: readonly number[];
  readonly sse: number;
  readonly r2: number | null;
};

/** Матрица плана со столбцом единиц впереди. */
function design(rows: readonly Row[]): number[][] {
  return rows.map((row) => [1, ...row.x]);
}

/** Симметричное произведение Xᵀ·X. */
function gram(X: readonly (readonly number[])[]): number[][] {
  const k = X[0].length;
  const out = Array.from({ length: k }, () => new Array<number>(k).fill(0));
  for (const row of X) {
    for (let i = 0; i < k; i += 1) {
      for (let j = i; j < k; j += 1) out[i][j] += row[i] * row[j];
    }
  }
  for (let i = 0; i < k; i += 1) {
    for (let j = 0; j < i; j += 1) out[i][j] = out[j][i];
  }
  return out;
}

function moment(X: readonly (readonly number[])[], y: readonly number[]): number[] {
  const k = X[0].length;
  const out = new Array<number>(k).fill(0);
  for (let r = 0; r < X.length; r += 1) {
    for (let i = 0; i < k; i += 1) out[i] += X[r][i] * y[r];
  }
  return out;
}

/**
 * Решение системы с симметричной положительно определённой матрицей.
 *
 * Разложение Холецкого, а не обращение матрицы. Разница не в скорости: у
 * обращения вдвое хуже с точностью, и статья ровно об этом, так что делать
 * внутри доски то, против чего она предостерегает, было бы странно.
 *
 * Возвращает `null`, если матрица вырождена: у задачи тогда нет одного
 * решения, и выдать какое-то одно значило бы соврать.
 */
export function solveSymmetric(
  A: readonly (readonly number[])[],
  b: readonly number[],
): number[] | null {
  const k = b.length;
  const L = Array.from({ length: k }, () => new Array<number>(k).fill(0));

  for (let i = 0; i < k; i += 1) {
    for (let j = 0; j <= i; j += 1) {
      let sum = A[i][j];
      for (let t = 0; t < j; t += 1) sum -= L[i][t] * L[j][t];
      if (i === j) {
        if (sum <= 1e-12) return null;
        L[i][i] = Math.sqrt(sum);
      } else {
        L[i][j] = sum / L[j][j];
      }
    }
  }

  const z = new Array<number>(k).fill(0);
  for (let i = 0; i < k; i += 1) {
    let sum = b[i];
    for (let t = 0; t < i; t += 1) sum -= L[i][t] * z[t];
    z[i] = sum / L[i][i];
  }

  const out = new Array<number>(k).fill(0);
  for (let i = k - 1; i >= 0; i -= 1) {
    let sum = z[i];
    for (let t = i + 1; t < k; t += 1) sum -= L[t][i] * out[t];
    out[i] = sum / L[i][i];
  }
  return out;
}

/**
 * Метод наименьших квадратов по нескольким признакам, при желании с гребнем.
 *
 * `ridge` — множитель λ у штрафа за длину вектора коэффициентов. Штраф не
 * трогает свободный член: сдвиг всего отклика на константу не должен ничего
 * стоить, иначе решение зависело бы от того, в каких единицах измерен ноль.
 */
export function fit(rows: readonly Row[], ridge = 0): Fit | null {
  if (rows.length === 0) return null;
  const X = design(rows);
  const y = rows.map((row) => row.y);
  const A = gram(X);

  if (ridge > 0) {
    for (let i = 1; i < A.length; i += 1) A[i][i] += ridge;
  }

  const beta = solveSymmetric(A, moment(X, y));
  if (beta === null) return null;

  const mean = y.reduce((total, value) => total + value, 0) / y.length;
  const residuals: number[] = [];
  let sse = 0;
  let sst = 0;
  for (let r = 0; r < rows.length; r += 1) {
    let hat = 0;
    for (let i = 0; i < beta.length; i += 1) hat += beta[i] * X[r][i];
    const residual = y[r] - hat;
    residuals.push(residual);
    sse += residual * residual;
    sst += (y[r] - mean) ** 2;
  }
  return { beta, residuals, sse, r2: sst === 0 ? null : 1 - sse / sst };
}

/**
 * Число обусловленности матрицы плана — отношение её сингулярных чисел.
 *
 * Считается через собственные числа симметричной матрицы Xᵀ·X: для двух
 * признаков плюс свободный член это матрица три на три, и её спектр берётся
 * методом Якоби за десяток оборотов. Для доски этого с запасом.
 *
 * Возвращает обусловленность самой X. Обусловленность Xᵀ·X ровно вдвое хуже
 * по порядку — она равна квадрату, — и именно это статья и показывает.
 */
export function condition(rows: readonly Row[]): number {
  const A = gram(design(rows)).map((row) => [...row]);
  const k = A.length;

  for (let sweep = 0; sweep < 60; sweep += 1) {
    let off = 0;
    for (let i = 0; i < k; i += 1) {
      for (let j = i + 1; j < k; j += 1) off += A[i][j] * A[i][j];
    }
    if (off < 1e-20) break;

    for (let p = 0; p < k; p += 1) {
      for (let q = p + 1; q < k; q += 1) {
        if (Math.abs(A[p][q]) < 1e-18) continue;
        const theta = (A[q][q] - A[p][p]) / (2 * A[p][q]);
        const t =
          Math.sign(theta || 1) / (Math.abs(theta) + Math.sqrt(theta * theta + 1));
        const c = 1 / Math.sqrt(t * t + 1);
        const s = t * c;
        for (let i = 0; i < k; i += 1) {
          const ip = A[i][p];
          const iq = A[i][q];
          A[i][p] = c * ip - s * iq;
          A[i][q] = s * ip + c * iq;
        }
        for (let i = 0; i < k; i += 1) {
          const pi = A[p][i];
          const qi = A[q][i];
          A[p][i] = c * pi - s * qi;
          A[q][i] = s * pi + c * qi;
        }
      }
    }
  }

  let big = 0;
  let small = Number.POSITIVE_INFINITY;
  for (let i = 0; i < k; i += 1) {
    const value = Math.max(A[i][i], 0);
    if (value > big) big = value;
    if (value < small) small = value;
  }
  if (small <= 0) return Number.POSITIVE_INFINITY;
  // Собственные числа Xᵀ·X — это квадраты сингулярных чисел X.
  return Math.sqrt(big / small);
}
