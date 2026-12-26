/** Урок «Понятие вектора», блок: размерность. */

import type { Block } from "../studio-lesson-model";

export const RAZMERNOST: Block = {
  id: "razmernost",
  title: { ru: "Сколько чисел, столько измерений", en: "As many numbers, as many dimensions" },
  items: [
    {
      kind: "choice",
      id: "razmernost-count",
      prompt: {
        ru: "Ключевой кадр в «КАДР-7» хранится так: (x, y, \поворот, \масштаб, \прозрачность). В пространстве какой размерности живёт эта запись?",
        en: "A keyframe in KADR-7 is stored as (x, y, \rotation, \scale, \opacity). What dimension does this record live in?",
      },
      hint: {
        ru: "Считать нужно координаты, а не те из них, которые можно нарисовать.",
        en: "Count the coordinates, not the ones that happen to be drawable.",
      },
      recap: {
        ru: "Пять чисел — пять измерений. То, что три из них не про геометрию, размерности не мешает.",
        en: "Five numbers, five dimensions. That three of them are not geometric does not bother the dimension at all.",
      },
      options: [
        {
          id: "five",
          correct: true,
          label: { ru: "Пятимерном", en: "Five-dimensional" },
          why: {
            ru: "Да. Размерность — это просто количество координат, и никакого другого смысла в ней нет.",
            en: "Yes. Dimension is just the count of coordinates; it carries no other meaning.",
          },
        },
        {
          id: "two",
          correct: false,
          label: { ru: "Двумерном: только x и y настоящие координаты", en: "Two-dimensional: only x and y are real coordinates" },
          why: {
            ru: "Понятное желание, но координата не обязана быть расстоянием. Прозрачность — такое же число в наборе, как и x.",
            en: "An understandable wish, but a coordinate need not be a distance. Opacity is as much a number in the tuple as x.",
          },
        },
        {
          id: "three",
          correct: false,
          label: { ru: "Трёхмерном: больше трёх осей не бывает", en: "Three-dimensional: there are no more than three axes" },
          why: {
            ru: "Трёх осей не бывает нарисовать. Записать — бывает сколько угодно, и вся аналитика на этом стоит.",
            en: "Three is the limit for drawing. For writing there is no limit, and all of analytics rests on that.",
          },
        },
        {
          id: "one",
          correct: false,
          label: { ru: "Одномерном: это же один кадр", en: "One-dimensional: it is a single frame" },
          why: {
            ru: "Размерность считает координаты внутри записи, а не количество записей. Кадр один, а чисел в нём пять.",
            en: "Dimension counts coordinates inside the record, not records. There is one frame, and five numbers in it.",
          },
        },
      ],
    },
    {
      kind: "choice",
      id: "razmernost-draw",
      prompt: {
        ru: "Какой из этих векторов нельзя нарисовать стрелкой ни при каком масштабе?",
        en: "Which of these vectors cannot be drawn as an arrow at any scale?",
      },
      hint: {
        ru: "Масштаб лечит большие числа. Он не лечит количество осей.",
        en: "Scale cures large numbers. It does not cure the number of axes.",
      },
      recap: {
        ru: "Стрелка заканчивается на трёх координатах. Числа — не заканчиваются.",
        en: "The arrow runs out at three coordinates. The numbers do not.",
      },
      options: [
        {
          id: "four",
          correct: true,
          label: { ru: "(1, 0, −2, 6)", en: "(1, 0, −2, 6)" },
          why: {
            ru: "Четыре координаты требуют четырёх попарно перпендикулярных осей. Четвёртую поставить некуда — мы живём в трёхмерном мире.",
            en: "Four coordinates need four mutually perpendicular axes. There is nowhere to put the fourth — we live in three dimensions.",
          },
        },
        {
          id: "huge",
          correct: false,
          label: { ru: "(2600, −2599)", en: "(2600, −2599)" },
          why: {
            ru: "Рисуется, просто клетку придётся сделать крупнее. Величина чисел к размерности отношения не имеет.",
            en: "Draws fine, the cell just has to be bigger. The size of the numbers has nothing to do with dimension.",
          },
        },
        {
          id: "zeros",
          correct: false,
          label: { ru: "(0, 0, −4)", en: "(0, 0, −4)" },
          why: {
            ru: "Три координаты — три оси. Это стрелка, направленная строго вниз по третьей оси.",
            en: "Three coordinates, three axes. It is an arrow pointing straight down the third axis.",
          },
        },
        {
          id: "frac",
          correct: false,
          label: { ru: "(0,5, −1,25)", en: "(0.5, −1.25)" },
          why: {
            ru: "Дробные координаты рисуются не хуже целых — просто конец стрелки попадёт не в узел сетки.",
            en: "Fractional coordinates draw as well as whole ones — the tip simply lands between grid nodes.",
          },
        },
      ],
    },
  ],
};
