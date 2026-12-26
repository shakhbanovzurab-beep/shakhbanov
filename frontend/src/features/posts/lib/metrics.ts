/**
 * Расчёт метрик качества моделей для интерактивных блоков статьи.
 *
 * Считает здесь, а не в компоненте, по двум причинам. Во-первых, статья про
 * метрики обязана считать их правильно: неверное число в виджете хуже, чем
 * неверная формула в тексте, потому что читатель ему верит больше. Всё, что
 * ниже, покрыто тестами против значений, посчитанных вручную и sklearn.
 * Во-вторых, четыре виджета делят одни и те же формулы: precision у матрицы
 * ошибок и precision у ползунка порога обязаны совпадать до последнего знака,
 * а две реализации разойдутся на первой же правке.
 *
 * Неопределённое значение — `null`, а не 0 и не NaN. Precision при нулевом
 * знаменателе не равен нулю: модель не ошиблась, она просто не сказала
 * «положительный» ни разу. Виджет рисует прочерк и объясняет причину; ноль
 * на его месте был бы враньём, а NaN — аварией вёрстки.
 */

// --- Матрица ошибок -------------------------------------------------------

/** Четыре числа, из которых выводится вся пороговая классификация. */
export type Counts = {
  readonly tp: number;
  readonly fp: number;
  readonly fn: number;
  readonly tn: number;
};

/** Метрики, выводимые из матрицы ошибок. `null` — величина не определена. */
export type ClassificationScores = {
  readonly total: number;
  readonly prevalence: number | null;
  readonly accuracy: number | null;
  readonly errorRate: number | null;
  readonly precision: number | null;
  readonly recall: number | null;
  readonly specificity: number | null;
  readonly npv: number | null;
  readonly fpr: number | null;
  readonly fnr: number | null;
  readonly f1: number | null;
  readonly balanced: number | null;
  readonly mcc: number | null;
  readonly kappa: number | null;
  readonly youden: number | null;
};

/** Деление, честно сообщающее о нулевом знаменателе. */
function ratio(numerator: number, denominator: number): number | null {
  return denominator === 0 ? null : numerator / denominator;
}

/**
 * F-мера с весом β: во сколько раз полнота важнее точности.
 *
 * β = 1 — классическая F1, β = 2 — полнота вчетверо весомее (β² = 4),
 * β = 0.5 — вчетверо весомее точность. Не определена, когда не определена
 * хотя бы одна из составляющих или когда обе равны нулю: гармоническое
 * среднее нулей — это 0/0, а не ноль.
 */
export function fBeta(
  precision: number | null,
  recall: number | null,
  beta: number,
): number | null {
  if (precision === null || recall === null) return null;
  const b2 = beta * beta;
  const denominator = b2 * precision + recall;
  return denominator === 0 ? null : ((1 + b2) * precision * recall) / denominator;
}

/**
 * Коэффициент корреляции Мэтьюса.
 *
 * Единственная из ходовых метрик, которая учитывает все четыре клетки матрицы
 * и остаётся честной при любом перекосе классов. Не определена, когда хотя бы
 * одна из четырёх сумм по строке или столбцу равна нулю: модель назвала все
 * объекты одним классом, корреляции с ответом у константы нет, а 0/0 в
 * знаменателе показывать нечем.
 */
export function mcc({ tp, fp, fn, tn }: Counts): number | null {
  const denominator = Math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn));
  return denominator === 0 ? null : (tp * tn - fp * fn) / denominator;
}

/** Каппа Коэна: согласие сверх того, что дало бы случайное угадывание. */
export function kappa({ tp, fp, fn, tn }: Counts): number | null {
  const n = tp + fp + fn + tn;
  if (n === 0) return null;
  const observed = (tp + tn) / n;
  const expected = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / (n * n);
  return expected === 1 ? null : (observed - expected) / (1 - expected);
}

/** Весь набор пороговых метрик разом. */
export function derive(counts: Counts): ClassificationScores {
  const { tp, fp, fn, tn } = counts;
  const total = tp + fp + fn + tn;
  const accuracy = ratio(tp + tn, total);
  const precision = ratio(tp, tp + fp);
  const recall = ratio(tp, tp + fn);
  const specificity = ratio(tn, tn + fp);

  return {
    total,
    prevalence: ratio(tp + fn, total),
    accuracy,
    errorRate: accuracy === null ? null : 1 - accuracy,
    precision,
    recall,
    specificity,
    npv: ratio(tn, tn + fn),
    fpr: specificity === null ? null : 1 - specificity,
    fnr: recall === null ? null : 1 - recall,
    f1: fBeta(precision, recall, 1),
    balanced: recall === null || specificity === null ? null : (recall + specificity) / 2,
    mcc: mcc(counts),
    kappa: kappa(counts),
    youden: recall === null || specificity === null ? null : recall + specificity - 1,
  };
}

// --- Ранжирование по баллу ------------------------------------------------

/** Объект с оценкой модели и истинной меткой. */
export type Scored = { readonly score: number; readonly label: 0 | 1 };

/** Точка кривой: пара координат и породивший её порог. */
export type CurvePoint = {
  readonly x: number;
  readonly y: number;
  readonly threshold: number;
};

/**
 * Матрица ошибок при заданном пороге.
 *
 * Порог включающий: объект с баллом ровно на пороге считается положительным.
 * Так же поступает `predict` у sklearn при `>= 0.5`, и расхождение здесь
 * ломало бы сверку читателя с его собственным ноутбуком.
 */
export function confuse(data: readonly Scored[], threshold: number): Counts {
  let tp = 0;
  let fp = 0;
  let fn = 0;
  let tn = 0;
  for (const { score, label } of data) {
    const positive = score >= threshold;
    if (label === 1) {
      if (positive) tp += 1;
      else fn += 1;
    } else if (positive) fp += 1;
    else tn += 1;
  }
  return { tp, fp, fn, tn };
}

/** Накопленные TP и FP на пороге, ниже которого ещё ничего не сказано. */
type Step = { readonly threshold: number; readonly tp: number; readonly fp: number };

/**
 * Один проход по выборке, отсортированной по убыванию балла.
 *
 * Считать кривую по равномерной сетке порогов нельзя: между двумя соседними
 * баллами ничего не происходит, а на совпадающих баллах происходит сразу
 * несколько переходов. Сетка сгладила бы ступеньку, которой на самом деле
 * нет, и завысила бы AUC на данных с повторяющимися баллами. Поэтому пороги —
 * это сами баллы, а объекты с равным баллом переходят в положительные разом,
 * одной ступенькой.
 *
 * Проход один, а не по порогу на объект: у ползунка порога кривые
 * пересчитываются на каждое движение, и квадратичный перебор здесь виден
 * глазом на выборке в тысячу объектов.
 */
function sweep(data: readonly Scored[]): Step[] {
  const sorted = [...data].sort((a, b) => b.score - a.score);
  const steps: Step[] = [];
  let tp = 0;
  let fp = 0;
  for (let i = 0; i < sorted.length; i += 1) {
    if (sorted[i].label === 1) tp += 1;
    else fp += 1;
    // Ступенька закрывается только там, где следующий балл отличается:
    // иначе часть объектов с тем же баллом осталась бы по другую сторону
    // порога, которого между ними нет.
    if (i + 1 === sorted.length || sorted[i + 1].score !== sorted[i].score) {
      steps.push({ threshold: sorted[i].score, tp, fp });
    }
  }
  return steps;
}

/**
 * ROC-кривая в координатах (FPR, TPR).
 *
 * Начинается в (0, 0) — порог выше максимального балла, положительным не
 * назван никто. Заканчивается в (1, 1) — положительными названы все.
 */
export function rocCurve(data: readonly Scored[]): CurvePoint[] {
  const positives = data.reduce((sum, item) => sum + item.label, 0);
  const negatives = data.length - positives;
  if (positives === 0 || negatives === 0) return [];

  const points: CurvePoint[] = [{ x: 0, y: 0, threshold: Number.POSITIVE_INFINITY }];
  for (const step of sweep(data)) {
    points.push({ x: step.fp / negatives, y: step.tp / positives, threshold: step.threshold });
  }
  return points;
}

/**
 * PR-кривая в координатах (Recall, Precision).
 *
 * Точки идут от самого строгого порога к самому мягкому, то есть слева
 * направо по полноте. Начальной точки в (0, 1) здесь нет намеренно: при
 * пороге выше всех баллов точность не определена, и рисовать её единицей —
 * значит показать читателю идеальный участок кривой, которого нет.
 */
export function prCurve(data: readonly Scored[]): CurvePoint[] {
  const positives = data.reduce((sum, item) => sum + item.label, 0);
  if (positives === 0) return [];

  const points: CurvePoint[] = [];
  for (const step of sweep(data)) {
    points.push({
      x: step.tp / positives,
      y: step.tp / (step.tp + step.fp),
      threshold: step.threshold,
    });
  }
  return points;
}

/**
 * Площадь под кривой методом трапеций.
 *
 * Для ROC трапеции — единственно верный способ: на совпадающих баллах кривая
 * идёт по диагонали, и ступенчатая сумма завысила бы площадь ровно на эту
 * диагональ. Совпадает с `roc_auc_score`.
 */
export function areaUnder(points: readonly CurvePoint[]): number | null {
  if (points.length < 2) return null;
  let area = 0;
  for (let i = 1; i < points.length; i += 1) {
    const left = points[i - 1];
    const right = points[i];
    area += ((right.x - left.x) * (left.y + right.y)) / 2;
  }
  return area;
}

/**
 * Average Precision: площадь под PR-кривой прямоугольниками.
 *
 * Здесь, в отличие от ROC, трапеции запрещены. PR-кривая между соседними
 * порогами не прямая, и линейная интерполяция даёт заметно оптимистичную
 * оценку — это давняя известная ошибка (Davis & Goadrich, 2006). Формула
 * та же, что у `average_precision_score`: сумма приростов полноты,
 * взвешенных точностью в конце каждого прироста.
 */
export function averagePrecision(data: readonly Scored[]): number | null {
  const curve = prCurve(data);
  if (curve.length === 0) return null;
  let area = 0;
  let previousRecall = 0;
  for (const point of curve) {
    area += (point.x - previousRecall) * point.y;
    previousRecall = point.x;
  }
  return area;
}

/** ROC-AUC. Не определён, когда в выборке один класс: сравнивать не с чем. */
export function rocAuc(data: readonly Scored[]): number | null {
  return areaUnder(rocCurve(data));
}

/**
 * Log Loss — средняя логарифмическая потеря на вероятностях.
 *
 * Вероятности подрезаются у краёв: уверенная ошибка при p = 0 даёт
 * бесконечность, и одно такое предсказание обратило бы в бесконечность всю
 * метрику. Так же поступает `log_loss` у sklearn, там подрезка равна 1e-15.
 */
export function logLoss(data: readonly Scored[], eps = 1e-15): number | null {
  if (data.length === 0) return null;
  let sum = 0;
  for (const { score, label } of data) {
    const p = Math.min(Math.max(score, eps), 1 - eps);
    sum += label === 1 ? -Math.log(p) : -Math.log(1 - p);
  }
  return sum / data.length;
}

/** Скор Брайера — средний квадрат отклонения вероятности от факта. */
export function brier(data: readonly Scored[]): number | null {
  if (data.length === 0) return null;
  let sum = 0;
  for (const { score, label } of data) sum += (score - label) ** 2;
  return sum / data.length;
}

// --- Оформление чисел -----------------------------------------------------

/** Число метрики для показа: прочерк вместо неопределённого значения. */
export function show(value: number | null, digits = 3): string {
  return value === null ? "—" : value.toFixed(digits);
}

/** То же в процентах. */
export function percent(value: number | null, digits = 1): string {
  return value === null ? "—" : `${(value * 100).toFixed(digits)}%`;
}
