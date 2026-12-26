/** Подписи доски «квадраты против модулей» на двух языках. */

export const TEXT = {
  ru: {
    slope: "Наклон: балл за час подготовки",
    intercept: "Свободный член: балл при нуле часов",
    look: "Что показывать",
    squares: "квадраты остатков",
    lines: "только промахи",
    best: "Поставить лучшую прямую",
    shuffle: "Другая выборка",
    slopeBest: "Лучший наклон",
    figure: "Двенадцать студентов, прямая и квадраты остатков",
    sse: "Сумма квадратов",
    mse: "Средний квадрат",
    mae: "Средний модуль",
    r2: "R²",
    gap: "Хуже лучшей на",
    hint: "Двигайте ползунки и следите за суммой квадратов. Победить кнопку не получится: у задачи ровно один минимум, и он считается формулой.",
    exact:
      "Это и есть решение методом наименьших квадратов. Сумма квадратов минимальна, и никакой другой парой чисел её не уменьшить — у выпуклой задачи с полным рангом минимум ровно один, и он выписывается формулой, а не подбирается.",
    close:
      "Близко, но не минимум. Обратите внимание, чего стоит промах: у квадратов площадь растёт как квадрат стороны, поэтому одна далёкая точка тянет прямую сильнее, чем несколько близких вместе. Отсюда и чувствительность метода к выбросам.",
    far: "Далеко от минимума. Площадь квадратов — это и есть то число, которое метод уменьшает; сейчас её видно глазом, без всяких формул.",
  },
  en: {
    slope: "Slope: points per hour of study",
    intercept: "Intercept: score at zero hours",
    look: "What to show",
    squares: "squares of residuals",
    lines: "misses only",
    best: "Set the best line",
    shuffle: "Another sample",
    slopeBest: "Best slope",
    figure: "Twelve students, a line and the squares of the residuals",
    sse: "Sum of squares",
    mse: "Mean square",
    mae: "Mean absolute",
    r2: "R²",
    gap: "Worse than best by",
    hint: "Move the sliders and watch the sum of squares. You cannot beat the button: the problem has exactly one minimum and it is computed by a formula.",
    exact:
      "This is the least-squares solution. The sum of squares is minimal and no other pair of numbers lowers it — a convex full-rank problem has exactly one minimum, and it is written out by a formula rather than searched for.",
    close:
      "Close, but not the minimum. Note what a miss costs: the area of a square grows as the square of its side, so one distant point pulls the line harder than several near ones together. Hence the method's sensitivity to outliers.",
    far: "Far from the minimum. The area of the squares is the very number the method reduces; right now you can see it by eye, without any formulas.",
  },
} as const;
