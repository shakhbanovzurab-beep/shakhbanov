/** Подписи доски «k ближайших соседей» на двух языках. */

export const TEXT = {
  ru: {
    k: "Сколько соседей (k)",
    metric: "Чем мерить близость",
    euclidean: "Евклид",
    manhattan: "Манхэттен",
    chebyshev: "Чебышёв",
    weighting: "Как считать голоса",
    uniform: "Поровну",
    distance: "По расстоянию",
    show: "Показать",
    boundary: "Границу решения",
    plain: "Только точки",
    hint: "Перетащите красную точку по холсту — или наведите на неё фокус и двигайте стрелками.",
    handle: "Новый объект: перетаскивайте мышью или двигайте стрелками",
    position: "Где стоит объект",
    quick: "Быстро",
    one: "k = 1",
    three: "k = 3",
    seven: "k = 7",
    fifteen: "k = 15",
    answer: "Ответ",
    cats: "коты",
    dogs: "собаки",
    votes: "Голоса",
    nearest: "Ближайший сосед",
    farthest: "Дальний из k",
    figure: "Двадцать четыре наблюдения, новый объект и отрезки до его k ближайших соседей",
    verdictOne:
      "k = 1 отдаёт ответ одной точке. Граница обрастает островками вокруг каждого шумного наблюдения — вот те два пятна посреди чужих облаков. Формально ошибка на обучающей выборке равна нулю, и именно это должно настораживать: алгоритм запомнил данные, а не закономерность.",
    verdictBig:
      "Соседей столько, что в голосовании участвует половина выборки. Граница разгладилась до прямой — и заодно отрезала кусок своего же класса у края. Это другая крайность: модель стала слишком простой для этих данных.",
    verdictTie:
      "Ничья: классы набрали поровну. При чётном k и двух классах это обычное дело, и разрешается она произвольно — здесь по меньшей метке. Переключите голоса на «по расстоянию», и ничья исчезнет: ближний сосед весит больше дальнего.",
    verdictEdge:
      "Объект далеко от обоих облаков, но ответ всё равно выдаётся — и выглядит уверенным. k-NN не умеет говорить «не знаю»: он всегда находит k ближайших, даже если ближайшие за километр.",
    verdictOk:
      "Рабочая настройка. Попробуйте сменить метрику при том же k: состав соседей поменяется, а с ним иногда и ответ — на тех же данных и том же объекте.",
  },
  en: {
    k: "How many neighbours (k)",
    metric: "How to measure closeness",
    euclidean: "Euclidean",
    manhattan: "Manhattan",
    chebyshev: "Chebyshev",
    weighting: "How votes count",
    uniform: "Equally",
    distance: "By distance",
    show: "Show",
    boundary: "Decision boundary",
    plain: "Points only",
    hint: "Drag the red dot across the canvas — or focus it and move with the arrow keys.",
    handle: "New object: drag with the mouse or move with the arrow keys",
    position: "Where the object stands",
    quick: "Quick",
    one: "k = 1",
    three: "k = 3",
    seven: "k = 7",
    fifteen: "k = 15",
    answer: "Answer",
    cats: "cats",
    dogs: "dogs",
    votes: "Votes",
    nearest: "Nearest neighbour",
    farthest: "Farthest of the k",
    figure: "Twenty-four observations, the new object and lines to its k nearest neighbours",
    verdictOne:
      "k = 1 hands the answer to a single point. The boundary grows islands around every noisy observation — those two blobs inside the wrong clouds. The training error is formally zero, and that is exactly what should worry you: the algorithm memorised the data, not the pattern.",
    verdictBig:
      "So many neighbours that half the sample votes. The boundary smoothed into a line — and cut off a corner of its own class along the way. This is the other extreme: the model became too simple for this data.",
    verdictTie:
      "A tie: the classes scored equally. With an even k and two classes this is routine, and it is broken arbitrarily — here by the smaller label. Switch votes to «by distance» and the tie disappears: a near neighbour weighs more than a far one.",
    verdictEdge:
      "The object is far from both clouds, yet an answer still comes out — and looks confident. k-NN cannot say «I don't know»: it always finds k nearest, even if the nearest are a mile away.",
    verdictOk:
      "A workable setting. Try changing the metric at the same k: the set of neighbours changes, and with it sometimes the answer — on the same data and the same object.",
  },
} as const;
