/** Подписи доски «нормальные уравнения» на двух языках. */

export const TEXT = {
  ru: {
    hint: "Щёлкните по полю, чтобы добавить точку. Повторный щелчок рядом с точкой убирает её. С клавиатуры: стрелки двигают прицел, Enter ставит и убирает.",
    handle: "Поле точек: щелчок ставит точку, стрелки двигают прицел, Enter ставит и убирает",
    figure: "Поле для точек и прямая наименьших квадратов по ним",
    clear: "Начать заново",
    count: "Точек",
    b0: "Свободный член β₀",
    b1: "Наклон β₁",
    sse: "Сумма квадратов",
    gram: "XᵀX",
    moment: "Xᵀy",
    none: "—",
    empty:
      "Точек мало. Одна точка не задаёт прямую: через неё их проходит бесконечно много, и матрица XᵀX вырождена — у системы нет единственного решения. Формула не «ошибается», она честно сообщает, что ответа нет.",
    exact:
      "Две точки — и прямая проходит ровно через обе. Сумма квадратов равна нулю, минимизировать нечего: это решение системы двух уравнений с двумя неизвестными, а не метод наименьших квадратов. Поставьте третью точку в стороне от прямой — вот тогда начнётся собственно метод.",
    working:
      "Вот теперь работает метод наименьших квадратов. Прямая не проходит ни через одну точку в точности, зато сумма квадратов расстояний до неё минимальна — и посчитана она не перебором, а решением системы XᵀX·β = Xᵀy, числа которой стоят на табло. Добавляйте точки и следите, как меняются обе матрицы.",
    singular:
      "Все точки встали на одну вертикаль: признак не меняется, и его дисперсия равна нулю. Матрица XᵀX вырождается, и наклона не существует — по одному значению признака о зависимости узнать нечего.",
  },
  en: {
    hint: "Click the field to add a point. Clicking near an existing point removes it. From the keyboard: arrows move the crosshair, Enter adds and removes.",
    handle: "Point field: click to add a point, arrows move the crosshair, Enter adds and removes",
    figure: "A field of points and the least-squares line through them",
    clear: "Start over",
    count: "Points",
    b0: "Intercept β₀",
    b1: "Slope β₁",
    sse: "Sum of squares",
    gram: "XᵀX",
    moment: "Xᵀy",
    none: "—",
    empty:
      "Too few points. A single point does not define a line: infinitely many pass through it, and XᵀX is singular — the system has no unique solution. The formula is not «wrong», it honestly reports that there is no answer.",
    exact:
      "Two points — and the line passes exactly through both. The sum of squares is zero, there is nothing to minimise: this is solving two equations in two unknowns, not least squares. Put a third point off the line, and only then does the method itself begin.",
    working:
      "Now least squares is at work. The line passes exactly through none of the points, yet the sum of squared distances to it is minimal — and it was found not by search but by solving XᵀX·β = Xᵀy, whose numbers are on the panel. Add points and watch both matrices change.",
    singular:
      "All the points landed on one vertical: the feature does not vary and its variance is zero. XᵀX degenerates and no slope exists — one value of the feature says nothing about a relation.",
  },
} as const;
