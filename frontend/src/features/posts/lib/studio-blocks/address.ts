/** Урок «Понятие вектора», блок: адрес против маршрута. */

import type { Block } from "../studio-lesson-model";

export const ADRES: Block = {
  id: "adres",
  title: { ru: "Где стоит и куда летит", en: "Where it stands, where it flies" },
  items: [
    {
      kind: "spot",
      id: "adres-note",
      prompt: {
        ru: "Заметка Лёвы, приклеенная к монитору. Три утверждения, и одно из них — то самое, из-за которого заставка и рассыпалась. Щёлкните по вранью.",
        en: "Lyova's note, stuck to the monitor. Three statements, and one of them is the reason the intro fell apart. Click the lie.",
      },
      hint: {
        ru: "Проверьте среднее утверждение на самолётике, который стоит не в начале координат.",
        en: "Test the middle statement on a plane that is not sitting at the origin.",
      },
      recap: {
        ru: "Координаты конца — это адрес конца. Координатами вектора они становятся только тогда, когда начало лежит в нуле.",
        en: "The end point's coordinates are the end point's address. They double as the vector's coordinates only when the start sits at zero.",
      },
      claims: [
        {
          bad: false,
          text: {
            ru: "Точка отвечает на вопрос «где», вектор — на вопрос «куда и насколько».",
            en: "A point answers «where». A vector answers «which way and how far».",
          },
          why: {
            ru: "Здесь Лёва прав, и это лучшая строчка на всём стикере.",
            en: "Lyova is right here, and it is the best line on the whole sticker.",
          },
        },
        {
          bad: true,
          text: {
            ru: "Координаты вектора — это координаты той точки, в которую он приводит.",
            en: "A vector's coordinates are the coordinates of the point it leads to.",
          },
          why: {
            ru: "Вот оно. Это верно ровно в одном случае — когда вектор отложен от начала координат. Лёва работал только с такими кадрами, правило запомнил без оговорки, а на кадре, где самолётик стартовал из (4, 2), оно немедленно соврало.",
            en: "There it is. True in exactly one case — when the vector starts at the origin. Lyova only ever worked with such frames, memorised the rule without the caveat, and on a frame where the plane started at (4, 2) it lied immediately.",
          },
        },
        {
          bad: false,
          text: {
            ru: "Одну и ту же пару чисел можно прочитать и как точку, и как вектор — по контексту.",
            en: "The same pair of numbers can be read as a point or as a vector, depending on context.",
          },
          why: {
            ru: "Правда, и довольно неприятная: запись не спасёт, различать смысл придётся самому.",
            en: "True, and rather inconvenient: the notation will not help you, you have to tell the meanings apart yourself.",
          },
        },
      ],
    },
    {
      kind: "number",
      id: "adres-count",
      prompt: {
        ru: "В восьмом кадре самолётик стоит в точке A(−3, 5), в девятом — в точке B(2, −1). Впишите координаты вектора ~AB~, то есть смещение между кадрами.",
        en: "In frame eight the plane sits at A(−3, 5); in frame nine, at B(2, −1). Enter the coordinates of ~AB~ — the displacement between the frames.",
      },
      hint: {
        ru: "Из конца вычесть начало, по каждой оси отдельно. По оси x: 2 − (−3). Минус перед отрицательным числом даёт плюс.",
        en: "End minus start, one axis at a time. Along x: 2 − (−3). A minus in front of a negative number turns into a plus.",
      },
      recap: {
        ru: "~AB~ = (2 − (−3), −1 − 5) = (5, −6). Пять вправо и шесть вниз.",
        en: "~AB~ = (2 − (−3), −1 − 5) = (5, −6). Five right and six down.",
      },
      slots: [
        { label: { ru: "по оси x", en: "along x" }, value: 5 },
        { label: { ru: "по оси y", en: "along y" }, value: -6 },
      ],
      miss: {
        ru: "Не сходится. Самая частая поломка тут — знак: вычитается начало из конца, а не наоборот, и 2 − (−3) равно пяти, а не минус одному.",
        en: "Does not add up. The usual break here is the sign: it is end minus start, not the reverse, and 2 − (−3) is five, not minus one.",
      },
    },
  ],
  spare: {
    kind: "number",
    id: "adres-spare",
    prompt: {
      ru: "Такой же кадр, числа попроще. Самолётик был в C(1, 1), стал в D(6, 4). Координаты ~CD~?",
      en: "Same kind of frame, gentler numbers. The plane was at C(1, 1) and is now at D(6, 4). Coordinates of ~CD~?",
    },
    hint: {
      ru: "6 − 1 и 4 − 1.",
      en: "6 − 1 and 4 − 1.",
    },
    recap: {
      ru: "(5, 3): пять вправо, три вверх. Заметьте, что ни одна из этих цифр не равна координатам точки D.",
      en: "(5, 3): five right, three up. Note that neither number matches D's own coordinates.",
    },
    slots: [
      { label: { ru: "по оси x", en: "along x" }, value: 5 },
      { label: { ru: "по оси y", en: "along y" }, value: 3 },
    ],
    miss: {
      ru: "Пока нет. Конец минус начало: сначала по горизонтали, потом по вертикали.",
      en: "Not yet. End minus start: horizontal first, then vertical.",
    },
  },
};
