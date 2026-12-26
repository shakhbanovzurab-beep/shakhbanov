/** Урок «Понятие вектора», блок: длина и нулевой вектор. */

import type { Block } from "../studio-lesson-model";

export const DLINA: Block = {
  id: "dlina",
  title: { ru: "Сколько это в клетках", en: "How far is that, in cells" },
  items: [
    {
      kind: "number",
      id: "dlina-calc",
      prompt: {
        ru: "Смещение за кадр равно (9, −12). Введите его длину. Она здесь целая — корень извлекается нацело.",
        en: "The per-frame displacement is (9, −12). Enter its length. It comes out whole — the root is exact.",
      },
      hint: {
        ru: "Координаты — катеты, длина — гипотенуза. √(81 + 144), и знаки под квадратом исчезают.",
        en: "The coordinates are the legs, the length is the hypotenuse. √(81 + 144), and the signs vanish under the square.",
      },
      recap: {
        ru: "√(81 + 144) = √(225) = 15. Минус во второй координате на длину не повлиял: расстояние отрицательным не бывает.",
        en: "√(81 + 144) = √(225) = 15. The minus in the second coordinate changed nothing: distance is never negative.",
      },
      slots: [{ label: { ru: "длина", en: "length" }, value: 15 }],
      miss: {
        ru: "Мимо. Складывать координаты нельзя — их нужно возвести в квадрат, сложить и взять корень. И минус при возведении пропадает.",
        en: "Not it. You cannot just add the coordinates — square them, add, take the root. And the minus dies in the squaring.",
      },
    },
    {
      kind: "choice",
      id: "dlina-zero",
      prompt: {
        ru: "В кадрах с 40-го по 52-й самолётик висит на месте: смещение равно (0, 0). Что можно сказать про этот вектор?",
        en: "From frame 40 to frame 52 the plane hangs still: the displacement is (0, 0). What can be said about this vector?",
      },
      hint: {
        ru: "Длина у него посчитается без труда. А вот попробуйте показать пальцем, куда он направлен.",
        en: "Its length computes easily enough. Now try pointing at the direction it goes.",
      },
      recap: {
        ru: "Нулевой вектор: длина ноль, направления нет. Это единственное законное исключение из правила «у вектора есть направление».",
        en: "The zero vector: length zero, no direction. It is the one lawful exception to «every vector has a direction».",
      },
      options: [
        {
          id: "zero",
          correct: true,
          label: {
            ru: "Длина равна нулю, а направление не определено",
            en: "Its length is zero and its direction is undefined",
          },
          why: {
            ru: "Именно так. Начало и конец совпали, показывать некуда — и это нормально, а не поломка.",
            en: "Just so. Start and end coincide, there is nothing to point at — and that is fine, not a fault.",
          },
        },
        {
          id: "notvector",
          correct: false,
          label: {
            ru: "Это вообще не вектор, а просто точка",
            en: "It is not a vector at all, just a point",
          },
          why: {
            ru: "Вектор, причём полноправный: у него есть координаты, его можно складывать и сравнивать. Просто он ничего не делает.",
            en: "It is a vector, and a full member: it has coordinates, it adds and compares. It simply does nothing.",
          },
        },
        {
          id: "anydir",
          correct: false,
          label: {
            ru: "Длина нулевая, а направление любое — куда угодно",
            en: "Zero length, and any direction you like",
          },
          why: {
            ru: "Соблазнительно, но нет. «Любое» и «неопределено» — разные вещи: определять направление здесь просто не по чему.",
            en: "Tempting, but no. «Any» and «undefined» are different: there is simply nothing here to define a direction by.",
          },
        },
        {
          id: "one",
          correct: false,
          label: {
            ru: "Длина равна единице: координат две, обе нулевые",
            en: "Length one: two coordinates, both zero",
          },
          why: {
            ru: "Количество координат — это размерность, а не длина. Длина считается корнем из суммы квадратов, и здесь она ноль.",
            en: "The count of coordinates is the dimension, not the length. Length is the root of the sum of squares, and here it is zero.",
          },
        },
      ],
    },
  ],
  spare: {
    kind: "number",
    id: "dlina-spare",
    prompt: {
      ru: "Ещё один целый корень. Длина вектора (−8, 6)?",
      en: "Another exact root. The length of (−8, 6)?",
    },
    hint: {
      ru: "64 + 36 = 100.",
      en: "64 + 36 = 100.",
    },
    recap: {
      ru: "Десять. Знак минус ушёл при возведении в квадрат — как и должен был.",
      en: "Ten. The minus disappeared in the squaring, exactly as it should.",
    },
    slots: [{ label: { ru: "длина", en: "length" }, value: 10 }],
    miss: {
      ru: "Пока нет. Возведите обе координаты в квадрат, сложите и извлеките корень.",
      en: "Not yet. Square both coordinates, add them, take the root.",
    },
  },
};
