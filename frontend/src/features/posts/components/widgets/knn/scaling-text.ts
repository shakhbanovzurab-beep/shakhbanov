/** Подписи доски «масштаб признаков» на двух языках. */

export const TEXT = {
  ru: {
    rub: "₽",
    years: "лет",
    hint: "Перетащите красную точку по левому холсту — правый повторит её положение в стандартизованных координатах. С клавиатуры: фокус на точке и стрелки.",
    handle: "Заявка: перетаскивайте мышью или двигайте стрелками",
    applicant: "Заявка",
    k: "Сколько соседей (k)",
    raw: "Как есть: рубли и годы",
    fitted: "После стандартизации",
    refused: "отказ",
    approved: "одобрено",
    answerRaw: "Ответ без масштабирования",
    answerFit: "Ответ после масштабирования",
    votesRaw: "Голоса без масштабирования",
    votesFit: "Голоса после",
    figureRaw: "Выборка в исходных единицах и отрезки до ближайших соседей",
    figureFit: "Та же выборка после стандартизации",
    verdictSame:
      "Здесь оба ответа совпали — так бывает, но заслуги масштабирования в этом нет. Подвигайте стаж: слева отрезки до соседей почти горизонтальны, то есть в расчёт идёт один доход, и совпадение держится на удаче.",
    verdictDiffer:
      "Один и тот же объект, одна и та же формула, одно и то же k — и разные ответы. Слева расстояние целиком задаёт доход: разница в тридцать тысяч рублей перевешивает разницу в пятнадцать лет стажа, потому что в сумме квадратов 30000² против 15². Справа оба признака приведены к одному разбросу, и стаж наконец участвует.",
  },
  en: {
    rub: "RUB",
    years: "yrs",
    hint: "Drag the red dot on the left canvas — the right one mirrors it in standardised coordinates. From the keyboard: focus the dot and use the arrows.",
    handle: "Application: drag with the mouse or move with the arrow keys",
    applicant: "Application",
    k: "How many neighbours (k)",
    raw: "As is: roubles and years",
    fitted: "After standardisation",
    refused: "refused",
    approved: "approved",
    answerRaw: "Answer without scaling",
    answerFit: "Answer after scaling",
    votesRaw: "Votes without scaling",
    votesFit: "Votes after",
    figureRaw: "The sample in original units with lines to the nearest neighbours",
    figureFit: "The same sample after standardisation",
    verdictSame:
      "Both answers agree here — that happens, but scaling gets no credit for it. Move the experience slider: on the left the lines to neighbours run almost horizontally, meaning income alone decides, and the agreement rests on luck.",
    verdictDiffer:
      "The same object, the same formula, the same k — and different answers. On the left distance is set entirely by income: thirty thousand roubles outweigh fifteen years of experience, because the sum of squares holds 30000² against 15². On the right both features share one spread, and experience finally counts.",
  },
} as const;
