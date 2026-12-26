/** Урок «Понятие вектора», блок: обозначение и порядок букв. */

import type { Block } from "../studio-lesson-model";

export const ZAPIS: Block = {
  id: "zapis",
  title: { ru: "Как это подписывают", en: "How it gets labelled" },
  items: [
    {
      kind: "choice",
      id: "zapis-order",
      prompt: {
        ru: "Под одной и той же стрелкой на монтажном листе стоят две подписи: ~PT~ и ~TP~. Рита говорит, что одна лишняя. Что здесь на самом деле произошло?",
        en: "The same arrow on the sheet carries two labels: ~PT~ and ~TP~. Rita says one of them is wrong. What actually happened here?",
      },
      hint: {
        ru: "Первая буква — начало, вторая — конец. Больше в этой записи нет ничего, но и этого хватает.",
        en: "First letter is the start, second is the end. There is nothing else in the notation, and nothing else is needed.",
      },
      recap: {
        ru: "Порядок букв — это направление, а не оформление. Переставили — получили другой вектор.",
        en: "Letter order is direction, not typography. Swap them and you have a different vector.",
      },
      options: [
        {
          id: "opposite",
          correct: true,
          label: {
            ru: "Это два разных вектора: они смотрят в противоположные стороны",
            en: "These are two different vectors: they point opposite ways",
          },
          why: {
            ru: "Именно. Длина у них одна, а направления встречные — значит, векторы разные. Под стрелкой должна остаться одна подпись, та, что совпадает с её остриём.",
            en: "Exactly. Same length, opposite directions — so they are different vectors. Only one label belongs under the arrow: the one that matches where the tip points.",
          },
        },
        {
          id: "same",
          correct: false,
          label: {
            ru: "Это один вектор, просто записанный двумя способами",
            en: "It is one vector written two ways",
          },
          why: {
            ru: "Так было бы, если бы буквы значили «концы отрезка». Но они значат «откуда» и «куда», и менять их местами — то же самое, что развернуть самолётик носом назад.",
            en: "That would hold if the letters just named the segment's ends. They name where from and where to, and swapping them turns the plane nose-backwards.",
          },
        },
        {
          id: "length",
          correct: false,
          label: {
            ru: "Это разные векторы: у них разная длина",
            en: "Different vectors: their lengths differ",
          },
          why: {
            ru: "Длина как раз одна и та же — это тот же отрезок. Различаются они не длиной, а направлением.",
            en: "The length is identical — it is the same segment. They differ in direction, not length.",
          },
        },
        {
          id: "single",
          correct: false,
          label: {
            ru: "Обе записи неверны: вектор обозначают одной буквой",
            en: "Both labels are wrong: a vector takes a single letter",
          },
          why: {
            ru: "Одной строчной буквой — можно, ~a~. Двумя большими — тоже можно, и это даже удобнее: сразу видно, где начало.",
            en: "A single lowercase letter works, ~a~. Two capitals work too, and they are more informative: you see where it starts.",
          },
        },
      ],
    },
    {
      kind: "multi",
      id: "zapis-what",
      prompt: {
        ru: "Рита просит вычеркнуть из списка всё, что вектором не является. Отметьте те записи, которые вектор всё-таки обозначают.",
        en: "Rita asks you to cross out everything on the list that is not a vector. Mark the entries that do denote a vector.",
      },
      hint: {
        ru: "Два подозрительных пункта: один описывает место, другой — число. Ни то ни другое не отвечает на вопрос «куда и насколько».",
        en: "Two suspects: one names a place, the other names a number. Neither answers «which way and how far».",
      },
      recap: {
        ru: "Черта или стрелка сверху — вектор. Модульные палочки — длина, то есть число. Скобки после большой буквы — точка.",
        en: "A bar or arrow on top means vector. Modulus bars mean length, that is, a number. Brackets after a capital letter mean a point.",
      },
      options: [
        {
          id: "bar",
          correct: true,
          label: { ru: "~MN~", en: "~MN~" },
          why: {
            ru: "Вектор из M в N. Классическая запись двумя буквами.",
            en: "The vector from M to N. The classic two-letter form.",
          },
        },
        {
          id: "arrow",
          correct: true,
          label: { ru: "~q~", en: "~q~" },
          why: {
            ru: "Вектор, названный одной буквой. Стрелка и черта сверху значат одно и то же.",
            en: "A vector named by one letter. The arrow and the bar above mean the same thing.",
          },
        },
        {
          id: "mod",
          correct: false,
          label: { ru: "|~MN~|", en: "|~MN~|" },
          why: {
            ru: "Это длина вектора — обычное число. У него нет направления, и в кадре им ничего не сдвинешь.",
            en: "That is the vector's length — a plain number. It has no direction, and it will not move anything on screen.",
          },
        },
        {
          id: "point",
          correct: false,
          label: { ru: "M(3, −1)", en: "M(3, −1)" },
          why: {
            ru: "Это точка: имя и её адрес. Адрес отвечает на «где», а вектор — на «куда и насколько».",
            en: "That is a point: a name and an address. An address answers «where», a vector answers «which way and how far».",
          },
        },
      ],
    },
  ],
  spare: {
    kind: "choice",
    id: "zapis-spare",
    prompt: {
      ru: "Ещё раз, короче. Самолётик вылетел из точки K и прилетел в точку W. Как подписать эту стрелку?",
      en: "Once more, shorter. The plane left point K and arrived at point W. How should the arrow be labelled?",
    },
    hint: {
      ru: "Сначала пишут то место, откуда началось движение.",
      en: "The place the motion started from comes first.",
    },
    recap: {
      ru: "Начало — первой буквой, конец — второй. Всегда в этом порядке.",
      en: "Start first, end second. Always in that order.",
    },
    options: [
      {
        id: "kw",
        correct: true,
        label: { ru: "~KW~", en: "~KW~" },
        why: { ru: "Да: из K в W.", en: "Yes: from K to W." },
      },
      {
        id: "wk",
        correct: false,
        label: { ru: "~WK~", en: "~WK~" },
        why: {
          ru: "Это обратный полёт — из W в K. Самолётик такого не делал.",
          en: "That is the return trip — from W to K. The plane never made it.",
        },
      },
    ],
  },
};
