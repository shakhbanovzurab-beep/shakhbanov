/**
 * Ландшафты потерь для градиентного спуска: невыпуклый пример, регрессия и классификация.
 *
 * Каталог отдельно от шага и геометрии: функции потерь — данные виджета, а
 * спуск и график одинаковы для любой из них.
 */

export type Loss = {
  readonly id: string;
  readonly ru: string;
  readonly en: string;
  /** Значение потерь в точке. */
  readonly f: (x: number) => number;
  /** Производная — тот самый «компас», который указывает вверх по склону. */
  readonly df: (x: number) => number;
};

export type LossGroup = { readonly ru: string; readonly en: string; readonly losses: readonly Loss[] };

const HUBER_DELTA = 1;
const QUANTILE_GAMMA = 0.75;
// Логарифм нуля не определён: вероятности поджимаются к границам интервала.
const PROBABILITY_FLOOR = 1e-10;

const sigmoid = (x: number): number => 1 / (1 + Math.exp(-x));

/** Невыпуклый ландшафт: несколько впадин, из которых спуск не всегда выбирается. */
export const NONCONVEX: Loss = {
  id: "nonconvex",
  ru: "Невыпуклая",
  en: "Non-convex",
  f: (x) => 0.5 * x + Math.sin(x) + Math.cos(2 * x) + 3,
  df: (x) => 0.5 + Math.cos(x) - 2 * Math.sin(2 * x),
};

const REGRESSION: readonly Loss[] = [
  {
    id: "mse",
    ru: "MSE (квадратичная)",
    en: "MSE (squared error)",
    f: (x) => 0.1 * x * x,
    df: (x) => 0.2 * x,
  },
  {
    id: "mae",
    ru: "MAE (модуль)",
    en: "MAE (absolute error)",
    f: (x) => Math.abs(x),
    df: (x) => (x === 0 ? 0 : Math.sign(x)),
  },
  {
    id: "huber",
    ru: "Huber Loss",
    en: "Huber loss",
    f: (x) => {
      const a = Math.abs(x);
      return a <= HUBER_DELTA ? 0.5 * x * x : HUBER_DELTA * (a - 0.5 * HUBER_DELTA);
    },
    df: (x) => (Math.abs(x) <= HUBER_DELTA ? x : HUBER_DELTA * Math.sign(x)),
  },
  {
    id: "log-cosh",
    ru: "Log-Cosh Loss",
    en: "Log-cosh loss",
    f: (x) => Math.log(Math.cosh(x)),
    df: (x) => Math.tanh(x),
  },
  {
    id: "quantile",
    ru: "Quantile Loss",
    en: "Quantile loss",
    f: (x) => (x >= 0 ? QUANTILE_GAMMA * x : (QUANTILE_GAMMA - 1) * x),
    df: (x) => (x >= 0 ? QUANTILE_GAMMA : QUANTILE_GAMMA - 1),
  },
  {
    // MAPE при y = 1 вырождается в |1 − ŷ|; множитель поднимает кривую до
    // остальных, иначе на общей шкале она почти прижата к оси.
    id: "mape",
    ru: "MAPE",
    en: "MAPE",
    f: (x) => Math.abs(1 - x) * 2,
    df: (x) => (x < 1 ? -2 : 2),
  },
  {
    // MSLE при y = 1: (log 2 − log(1 + ŷ))². Слева от −1 логарифм не
    // определён, поэтому там кривая держится на потолке.
    id: "msle",
    ru: "MSLE",
    en: "MSLE",
    f: (x) => {
      if (x <= -1) return 10;
      const diff = Math.log1p(1) - Math.log1p(x);
      return diff * diff;
    },
    df: (x) => (x <= -1 ? 0 : (-2 * (Math.log1p(1) - Math.log1p(x))) / (1 + x)),
  },
];

const CLASSIFICATION: readonly Loss[] = [
  {
    id: "log-loss",
    ru: "Log Loss (бинарная кросс-энтропия)",
    en: "Log loss (binary cross-entropy)",
    f: (x) => -Math.log(Math.max(sigmoid(x), PROBABILITY_FLOOR)),
    df: (x) => sigmoid(x) - 1,
  },
  {
    id: "categorical-ce",
    ru: "Categorical Cross-Entropy",
    en: "Categorical cross-entropy",
    f: (x) => -Math.log(Math.max(1 - sigmoid(x), PROBABILITY_FLOOR)),
    df: (x) => sigmoid(x),
  },
  {
    id: "hinge",
    ru: "Hinge Loss",
    en: "Hinge loss",
    f: (x) => Math.max(0, 1 - x),
    df: (x) => (x < 1 ? -1 : 0),
  },
  {
    id: "squared-hinge",
    ru: "Squared Hinge Loss",
    en: "Squared hinge loss",
    f: (x) => Math.max(0, 1 - x) ** 2,
    df: (x) => (x < 1 ? -2 * (1 - x) : 0),
  },
  {
    id: "exponential",
    ru: "Exponential Loss",
    en: "Exponential loss",
    f: (x) => Math.exp(-x),
    df: (x) => -Math.exp(-x),
  },
  {
    // KL-дивергенция при p = 0.5 между целевым распределением и σ(x).
    id: "kl",
    ru: "KL-дивергенция",
    en: "KL divergence",
    f: (x) => {
      const q = sigmoid(x);
      return (
        0.5 * Math.log(0.5 / Math.max(q, PROBABILITY_FLOOR)) +
        0.5 * Math.log(0.5 / Math.max(1 - q, PROBABILITY_FLOOR))
      );
    },
    df: (x) => sigmoid(x) - 0.5,
  },
];

export const GROUPS: readonly LossGroup[] = [
  { ru: "Регрессия", en: "Regression", losses: REGRESSION },
  { ru: "Классификация", en: "Classification", losses: CLASSIFICATION },
];

export const LOSSES: readonly Loss[] = [NONCONVEX, ...REGRESSION, ...CLASSIFICATION];
export const BY_ID = new Map(LOSSES.map((loss) => [loss.id, loss]));
