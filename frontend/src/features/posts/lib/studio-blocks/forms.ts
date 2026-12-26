/** Урок «Понятие вектора», блок: строка и столбец. */

import type { Block } from "../studio-lesson-model";

export const FORMY: Block = {
  id: "formy",
  title: { ru: "Строкой или столбцом", en: "Row or column" },
  items: [
    {
      kind: "multi",
      id: "formy-same",
      prompt: {
        ru: "Отметьте все записи, за которыми стоит тот же вектор, что и за (9, −2).",
        en: "Mark every entry that stands for the same vector as (9, −2).",
      },
      hint: {
        ru: "Скобки и разворот записи ничего не меняют. Меняет — количество чисел и их порядок.",
        en: "Brackets and orientation change nothing. The count of numbers and their order change everything.",
      },
      recap: {
        ru: "Круглые и квадратные скобки равноправны, строка и столбец — тоже. А вот третья координата, даже нулевая, делает вектор другим.",
        en: "Round and square brackets are interchangeable, and so are rows and columns. A third coordinate, even a zero one, makes it a different vector.",
      },
      options: [
        {
          id: "square",
          correct: true,
          label: { ru: "[9, −2]", en: "[9, −2]" },
          why: {
            ru: "Тот же вектор. Форма скобок — вопрос типографской привычки, не математики.",
            en: "Same vector. Bracket shape is a typesetting habit, not mathematics.",
          },
        },
        {
          id: "column",
          correct: true,
          label: {
            ru: "9 и −2, записанные столбцом",
            en: "9 and −2 written as a column",
          },
          why: {
            ru: "Тот же вектор, поставленный столбцом. Запятые здесь не нужны — их работу делает перенос строки.",
            en: "Same vector, stood on end. No commas needed here — the line break does their job.",
          },
        },
        {
          id: "three",
          correct: false,
          label: { ru: "(9, −2, 0)", en: "(9, −2, 0)" },
          why: {
            ru: "Три координаты вместо двух. Ноль выглядит безобидно, но он переселяет вектор в пространство — а это уже другое место жительства.",
            en: "Three coordinates instead of two. The zero looks harmless, but it moves the vector into space — a different address entirely.",
          },
        },
        {
          id: "flip",
          correct: false,
          label: { ru: "(−2, 9)", en: "(−2, 9)" },
          why: {
            ru: "Числа те же, места перепутаны. Первое число всегда считается по оси x, и переставить их — значит задать другое движение.",
            en: "Same numbers, wrong slots. The first number always counts along x; swapping them describes a different motion.",
          },
        },
      ],
    },
  ],
  spare: {
    kind: "choice",
    id: "formy-spare",
    prompt: {
      ru: "Зачем в таблице данных вообще понадобились и строки, и столбцы как векторы?",
      en: "Why would a data table need both its rows and its columns to be vectors?",
    },
    hint: {
      ru: "Подумайте, что описывает одна строка таблицы и что — один её столбец.",
      en: "Think about what a single row of a table describes, and what a single column does.",
    },
    recap: {
      ru: "Строка — один объект во всех признаках. Столбец — один признак у всех объектов. Оба — наборы чисел, оба — векторы.",
      en: "A row is one object across all features. A column is one feature across all objects. Both are number tuples; both are vectors.",
    },
    options: [
      {
        id: "views",
        correct: true,
        label: {
          ru: "Это два разных взгляда на одни данные: по объектам и по признакам",
          en: "They are two ways of reading the same data: by object and by feature",
        },
        why: {
          ru: "Да. Форма записи просто напоминает, откуда вектор вынут из таблицы.",
          en: "Yes. The written form is a reminder of where in the table the vector was taken from.",
        },
      },
      {
        id: "math",
        correct: false,
        label: {
          ru: "Строка и столбец подчиняются разным правилам сложения",
          en: "Rows and columns follow different addition rules",
        },
        why: {
          ru: "Нет: складываются они одинаково, покоординатно. Разница между ними станет существенной в теме матриц, и там она будет не про сложение.",
          en: "No: they add the same way, coordinate by coordinate. The distinction becomes real in the matrix topic, and it will not be about addition.",
        },
      },
    ],
  },
};
