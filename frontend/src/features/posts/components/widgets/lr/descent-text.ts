/** Подписи доски «градиентный спуск на задаче студентов» на двух языках. */

export const TEXT = {
  ru: {
    b0: "Свободный член β₀",
    b1: "Наклон β₁",
    one: "1 шаг",
    ten: "10 шагов",
    hundred: "100 шагов",
    reset: "Сбросить",
    figure: "Двенадцать студентов и прямая, которую двигает спуск",
    chart: "Средний квадрат ошибки по итерациям",
    iteration: "Итерация",
    value: "Средний квадрат",
    gradB0: "∂MSE/∂β₀",
    gradB1: "∂MSE/∂β₁",
    gap: "Выше минимума на",
    hint: "Поставьте прямую заведомо плохо, а потом отдайте шаги алгоритму.",
    start:
      "Прямая стоит там, где её поставили. Числа справа — это градиент: на сколько изменится средний квадрат ошибки, если подвинуть соответствующий коэффициент на единицу. Спуск делает шаг против них.",
    running:
      "Ошибка падает. Посмотрите на правый график: первые шаги съедают почти весь разрыв, дальше кривая выполаживается. Так и устроен спуск — вдали от дна склон крутой и шаги размашистые, у дна градиент гаснет и поправки мельчают сами собой.",
    settled:
      "Спуск пришёл туда же, где стоит закрытое решение: разрыв меньше сотой. Это и есть главное, что стоит вынести: у линейной регрессии ответ можно получить формулой за один шаг, и итерации нужны не для точности, а для тех случаев, когда матрица не помещается в память.",
    slow: "Градиент по наклону в разы больше, чем по свободному члену: часы идут от трёх до десяти, а столбец единиц — это единицы, и кривизна по осям разная. Из-за этого шаг приходится брать маленьким, и свободный член ползёт медленно. Ровно это и чинит приведение признаков к общему масштабу.",
  },
  en: {
    b0: "Intercept β₀",
    b1: "Slope β₁",
    one: "1 step",
    ten: "10 steps",
    hundred: "100 steps",
    reset: "Reset",
    figure: "Twelve students and the line the descent is moving",
    chart: "Mean squared error by iteration",
    iteration: "Iteration",
    value: "Mean square",
    gradB0: "∂MSE/∂β₀",
    gradB1: "∂MSE/∂β₁",
    gap: "Above the minimum by",
    hint: "Set the line deliberately badly, then hand the steps to the algorithm.",
    start:
      "The line sits where it was put. The numbers on the right are the gradient: by how much the mean squared error changes if the corresponding coefficient moves by one. The descent steps against them.",
    running:
      "The error is falling. Look at the right-hand chart: the first steps eat almost the whole gap, then the curve flattens. That is how descent works — far from the bottom the slope is steep and the steps sweeping, near it the gradient dies out and the corrections shrink by themselves.",
    settled:
      "The descent arrived where the closed-form solution already stands: the gap is under a hundredth. That is the main thing to take away: for linear regression the answer can be had by a formula in one step, and iterations are needed not for accuracy but for the cases where the matrix does not fit in memory.",
    slow: "The gradient in the slope is several times the one in the intercept: hours run from three to ten while the column of ones is ones, and the curvature differs by axis. Because of that the step has to be small and the intercept crawls. This is exactly what bringing features to a common scale fixes.",
  },
} as const;
