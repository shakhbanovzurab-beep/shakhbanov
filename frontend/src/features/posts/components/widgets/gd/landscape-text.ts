/** Подписи доски «ландшафт потерь» на двух языках. */

export const TEXT = {
  ru: {
    setup: "Признак",
    raw: "как есть",
    centred: "центрирован",
    rate: "Скорость обучения (η)",
    hint: "Перетащите точку по карте — это начальный набор параметров. Затем «Пуск». С клавиатуры: фокус на карте и стрелки.",
    handle: "Начальные параметры: перетаскивайте мышью или двигайте стрелками",
    run: "Пуск",
    stop: "Стоп",
    step: "Шаг",
    reset: "Сброс",
    axisW: "w — наклон прямой",
    axisB: "b — смещение прямой",
    bottom: "дно чаши: решение методом наименьших квадратов",
    iteration: "Итерация",
    value: "Потери",
    slope: "Длина градиента",
    kappa: "Вытянутость чаши (κ)",
    limit: "Порог устойчивости (2/λmax)",
    where: "Где стоим",
    legendUp: "градиент: вверх по склону",
    legendStep: "шаг: −η·градиент",
    figure: "Линии уровня потерь по двум параметрам, траектория спуска и стрелка градиента",
    overLimit:
      "Скорость обучения выше порога устойчивости. Это не «слишком быстро» — это неравенство: пока η больше 2/λmax, каждый шаг поперёк ложбины отбрасывает точку дальше, чем она была, и потери растут из любой начальной точки. Никакое удачное место старта тут не спасает.",
    diverged:
      "Спуск разошёлся: потери улетели в бесконечность. Обратите внимание, что шаг был направлен верно — вниз по склону. Верное направление и слишком длинный шаг дают не медленное обучение, а никакого.",
    settledRound:
      "Чаша круглая, и траектория идёт ко дну почти по прямой: направление наискорейшего спуска тут же и указывает на минимум. Так выглядит задача с числом обусловленности около единицы — и так почти никогда не выглядят настоящие задачи.",
    settledLong:
      "Спуск дошёл, но посмотрите на след: сначала резкий бросок поперёк ложбины, потом долгое сползание вдоль дна. Поперёк кривизна в десятки раз больше, и тот же самый η даёт там размашистый шаг, а вдоль — почти незаметный. Отсюда и разница в таблице статьи: наклон приходит за пять шагов, смещение ползёт три сотни.",
    ready:
      "Спуск ещё не начат: на карте показано то, что известно алгоритму в этой точке, и больше ничего. Сплошная стрелка — градиент: туда потери растут быстрее всего, и стоит она поперёк линии уровня, потому что вдоль неё потери не меняются вовсе. Пунктирная лежит на той же прямой, но в другую сторону и короче в η раз — это и есть шаг, который сделает «Пуск».",
    walking:
      "Спуск идёт. Сплошная стрелка показывает вверх по склону — туда потери растут быстрее всего; пунктирная той же линии, но в другую сторону и короче в η раз, и есть настоящий шаг.",
    stalled:
      "Предел итераций. Градиент вдоль дна ложбины настолько мал, что при этом η точка не успевает дойти за отведённые шаги. Обучение не сломалось — оно просто медленное, и именно против этого придумана вся инженерия оптимизаторов.",
  },
  en: {
    setup: "Feature",
    raw: "as is",
    centred: "centred",
    rate: "Learning rate (η)",
    hint: "Drag the dot across the map — it is the starting set of parameters. Then press Run. From the keyboard: focus the map and use the arrows.",
    handle: "Starting parameters: drag with the mouse or move with the arrow keys",
    run: "Run",
    stop: "Stop",
    step: "Step",
    reset: "Reset",
    axisW: "w — slope of the line",
    axisB: "b — intercept of the line",
    bottom: "bottom of the bowl: the least-squares solution",
    iteration: "Iteration",
    value: "Loss",
    slope: "Gradient length",
    kappa: "Elongation of the bowl (κ)",
    limit: "Stability threshold (2/λmax)",
    where: "Where we stand",
    legendUp: "gradient: uphill",
    legendStep: "step: −η·gradient",
    figure: "Loss contours over two parameters, the descent path and the gradient arrow",
    overLimit:
      "The learning rate is above the stability threshold. This is not «too fast» — it is an inequality: while η exceeds 2/λmax, every step across the valley throws the point further than it was, and the loss grows from any starting point. No lucky start helps here.",
    diverged:
      "The descent diverged: the loss flew to infinity. Note that the step pointed the right way — downhill. A correct direction with too long a step gives not slow training but none at all.",
    settledRound:
      "The bowl is round, and the path runs to the bottom almost in a straight line: the direction of steepest descent also points at the minimum. That is what a problem with a condition number near one looks like — and almost no real problem looks like that.",
    settledLong:
      "The descent arrived, but look at the trail: a sharp dash across the valley first, then a long crawl along its floor. Across, the curvature is tens of times larger, and the same η gives a sweeping step there and a barely visible one along. Hence the split in the article's table: the slope arrives in five steps, the intercept crawls for three hundred.",
    ready:
      "The descent has not started: the map shows what the algorithm knows at this point and nothing more. The solid arrow is the gradient — that is where the loss grows fastest, and it stands across the contour line, because along it the loss does not change at all. The dashed one lies on the same line but the other way and is η times shorter — that is the step Run will take.",
    walking:
      "The descent is running. The solid arrow points uphill — that is where the loss grows fastest; the dashed one lies along the same line but the other way and is η times shorter, and that is the actual step.",
    stalled:
      "Iteration limit. The gradient along the floor of the valley is so small that at this η the point cannot arrive within the steps allowed. Training is not broken — it is merely slow, and that is exactly what the whole engineering of optimisers was invented against.",
  },
} as const;
