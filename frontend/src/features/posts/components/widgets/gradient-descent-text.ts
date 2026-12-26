/** Подписи виджета «градиентный спуск» на двух языках. */

export const LABELS = {
  ru: {
    loss: "Функция потерь",
    start: "Начать обучение",
    stop: "Стоп",
    step: "Шаг",
    reset: "Сброс",
    origin: "Начальная точка (b)",
    rate: "Скорость обучения (η)",
    iteration: "Итерация",
    position: "Позиция b",
    value: "Потери",
    gradient: "Градиент",
    settled: "Сошлось: градиент погас, шаг стал незаметен",
    diverged: "Разошлось: шаг слишком велик, точку унесло",
    limit: "Предел итераций: спуск не успел дойти до дна",
    minimum: "локальный минимум",
    figure:
      "Спуск по ландшафту потерь: точка идёт против градиента, касательная показывает наклон",
  },
  en: {
    loss: "Loss function",
    start: "Start training",
    stop: "Stop",
    step: "Step",
    reset: "Reset",
    origin: "Starting point (b)",
    rate: "Learning rate (η)",
    iteration: "Iteration",
    position: "Position b",
    value: "Loss",
    gradient: "Gradient",
    settled: "Converged: the gradient died out, the step became negligible",
    diverged: "Diverged: the step was too large, the point flew off",
    limit: "Iteration limit: the descent did not reach the bottom",
    minimum: "local minimum",
    figure:
      "Descent along the loss landscape: the point moves against the gradient, the tangent shows the slope",
  },
} as const;
