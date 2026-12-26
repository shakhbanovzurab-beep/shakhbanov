/** Подписи доски «k-NN в регрессии» на двух языках. */

export const TEXT = {
  ru: {
    sqm: "м²",
    mln: "млн",
    k: "Сколько соседей (k)",
    weighting: "Как усреднять",
    uniform: "Простое среднее",
    distance: "Надарая — Ватсон",
    hint: "Перетащите красную точку вдоль оси площади. С клавиатуры: фокус на точке и стрелки влево-вправо.",
    handle: "Квартира: перетаскивайте мышью или двигайте стрелками",
    area: "Площадь",
    predicted: "Прогноз",
    nearest: "Ближайший сосед",
    span: "Разброс соседей",
    figure: "Пятнадцать квартир, ступенчатый прогноз k-NN и оцениваемая квартира",
    curve: "прогноз k-NN",
    verdictInside:
      "Прогноз — не кривая, а лесенка. Между двумя соседними квартирами состав k ближайших не меняется, поэтому ответ стоит на месте и прыгает только там, где один сосед сменяется другим. Надарая — Ватсон сглаживает ступени, но не убирает их.",
    verdictOutside:
      "Точка ушла за край данных — правее 80 м² в выборке нет ничего. Прогноз встал намертво: соседи у любой такой квартиры одни и те же, последние пятнадцать. k-NN не экстраполирует вовсе; линейная регрессия на этом месте продолжила бы прямую, а он отвечает константой и не сообщает, что вышел за пределы известного.",
  },
  en: {
    sqm: "m²",
    mln: "m",
    k: "How many neighbours (k)",
    weighting: "How to average",
    uniform: "Plain mean",
    distance: "Nadaraya — Watson",
    hint: "Drag the red dot along the area axis. From the keyboard: focus the dot and use left and right arrows.",
    handle: "Flat: drag with the mouse or move with the arrow keys",
    area: "Area",
    predicted: "Prediction",
    nearest: "Nearest neighbour",
    span: "Spread of neighbours",
    figure: "Fifteen flats, the step-shaped k-NN prediction and the flat being valued",
    curve: "k-NN prediction",
    verdictInside:
      "The prediction is not a curve but a staircase. Between two adjacent flats the set of k nearest does not change, so the answer stands still and jumps only where one neighbour replaces another. Nadaraya — Watson smooths the steps but does not remove them.",
    verdictOutside:
      "The point went past the edge of the data — there is nothing beyond 80 m² in the sample. The prediction froze: any such flat has the same neighbours, the last fifteen. k-NN does not extrapolate at all; linear regression would carry the line on, while this answers with a constant and never mentions that it left known ground.",
  },
} as const;
