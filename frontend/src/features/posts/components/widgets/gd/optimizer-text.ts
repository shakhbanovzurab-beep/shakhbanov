/** Подписи доски «четыре правила шага» на двух языках. */

export const TEXT = {
  ru: {
    rate: "Скорость обучения (η)",
    steps: "Сколько итераций",
    axisW: "w — наклон прямой",
    axisB: "b — смещение прямой",
    bottom: "дно чаши",
    leader: "Впереди",
    map: "Траектории на карте потерь",
    chart: "Потери по итерациям, шкала логарифмическая",
    figureChart: "Падение потерь по итерациям для четырёх правил шага",
    verdictEarly:
      "На коротком забеге инерция проигрывает. Momentum копит скорость поперёк ложбины и проносит точку мимо дна — на карте это видно как широкая петля. Adam идёт медленнее всех по другой причине: его первые шаги равны η, как бы крут ни был склон, и там, где обычный спуск съедает почти всю ошибку одним махом, Adam делает ровный мелкий шажок.",
    verdictLate:
      "Дальше картина переворачивается. Качание Momentum затухает, и накопленная скорость начинает тащить точку вдоль дна ложбины — там, где обычному спуску не хватает градиента. Nesterov делает то же самое, но считает наклон не там, где стоит, а там, куда его вынесет инерция, и потому тормозит перед дном, а не после.",
    verdictFar:
      "На длинной дистанции разрыв уже не в разах, а в порядках: обычный спуск ползёт вдоль ложбины по геометрической прогрессии со знаменателем (1 − η·λmin), а инерция превращает эту прогрессию в гораздо более быструю. Заметьте, что задача не поменялась ни на йоту — поменялось только правило, по которому из одного и того же градиента получается шаг.",
  },
  en: {
    rate: "Learning rate (η)",
    steps: "Iterations",
    axisW: "w — slope of the line",
    axisB: "b — intercept of the line",
    bottom: "bottom of the bowl",
    leader: "In the lead",
    map: "Paths on the loss map",
    chart: "Loss by iteration, logarithmic scale",
    figureChart: "Loss decay by iteration for four step rules",
    verdictEarly:
      "On a short run inertia loses. Momentum builds speed across the valley and carries the point past the bottom — on the map that shows as a wide loop. Adam is slowest for a different reason: its first steps equal η however steep the slope, and where plain descent eats almost the whole error in one go, Adam takes an even little stride.",
    verdictLate:
      "Further on the picture flips. The swinging of Momentum dies down, and the accumulated speed starts dragging the point along the floor of the valley — where plain descent runs out of gradient. Nesterov does the same but measures the slope not where it stands and rather where inertia will carry it, so it brakes before the bottom instead of after.",
    verdictFar:
      "Over a long distance the gap is no longer a factor but orders of magnitude: plain descent creeps along the valley as a geometric progression with ratio (1 − η·λmin), and inertia turns that progression into a far faster one. Note that the problem has not changed a jot — only the rule that turns one and the same gradient into a step.",
  },
} as const;
