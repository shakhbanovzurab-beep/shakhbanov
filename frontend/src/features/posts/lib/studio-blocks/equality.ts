/** Урок «Понятие вектора», блок: равенство. */

import type { Block } from "../studio-lesson-model";

export const RAVENSTVO: Block = {
  id: "ravenstvo",
  title: { ru: "Когда два дубля — один дубль", en: "When two takes are one take" },
  items: [
    {
      kind: "choice",
      id: "ravenstvo-trap",
      prompt: {
        ru: "Смещение в опорном дубле — (6, −8). Лёва предлагает заменить его на (−6, 8): «длина та же, я мерил». Что выйдет на экране?",
        en: "The reference take's displacement is (6, −8). Lyova suggests swapping in (−6, 8): «same length, I measured». What happens on screen?",
      },
      hint: {
        ru: "Длину он и правда померил верно: и там и там получится десять. Вопрос в том, куда после этого полетит самолётик.",
        en: "He did measure the length correctly: both come out as ten. The question is where the plane goes afterwards.",
      },
      recap: {
        ru: "Равенство длин — это одно условие из двух. Второе — направление, и оно здесь нарушено полностью.",
        en: "Equal lengths is one condition out of two. The second is direction, and here it is broken outright.",
      },
      options: [
        {
          id: "back",
          correct: true,
          label: {
            ru: "Самолётик пролетит столько же, но ровно в обратную сторону",
            en: "The plane travels the same distance, but exactly backwards",
          },
          why: {
            ru: "Да. Обе координаты сменили знак — это разворот на месте. Длина честно сохранилась, а вектор получился другой.",
            en: "Right. Both coordinates flipped sign — that is a turn on the spot. The length is honestly preserved, and the vector is a different one.",
          },
        },
        {
          id: "same",
          correct: false,
          label: {
            ru: "Ничего не изменится: длина сохранилась, значит, вектор тот же",
            en: "Nothing changes: length is preserved, so it is the same vector",
          },
          why: {
            ru: "Это и есть ловушка, в которую Лёва уже попал. Одинаковая длина не делает векторы равными — нужно ещё и одинаковое направление.",
            en: "That is precisely the trap Lyova already fell into. Equal length does not make vectors equal — the direction has to match too.",
          },
        },
        {
          id: "short",
          correct: false,
          label: {
            ru: "Самолётик улетит в ту же сторону, но вдвое короче",
            en: "The plane goes the same way but half as far",
          },
          why: {
            ru: "Длина не изменилась вовсе: √(36+64) в обоих случаях равно десяти. Изменились знаки, а знаки отвечают за сторону.",
            en: "The length did not change at all: √(36+64) is ten either way. The signs changed, and signs govern which way.",
          },
        },
        {
          id: "shift",
          correct: false,
          label: {
            ru: "Самолётик окажется в другой части кадра, но полетит так же",
            en: "The plane ends up elsewhere in frame but flies the same way",
          },
          why: {
            ru: "Смещение не говорит, где самолётик стоит, — оно говорит, куда он двинется. Место старта здесь вообще не участвует.",
            en: "A displacement does not say where the plane stands — it says where it moves. The starting place plays no part here.",
          },
        },
      ],
    },
    {
      kind: "multi",
      id: "ravenstvo-pick",
      prompt: {
        ru: "Опорное смещение — (−4, 3). Отметьте все дубли, которые ему равны.",
        en: "The reference displacement is (−4, 3). Mark every take equal to it.",
      },
      hint: {
        ru: "Алгебраически проверять быстрее, чем на глаз: обе координаты должны совпасть, каждая со своей.",
        en: "Checking algebraically beats eyeballing: both coordinates must match, each with its own counterpart.",
      },
      recap: {
        ru: "Равны те и только те, у кого совпали обе координаты. Место, откуда отложен вектор, в проверке не участвует.",
        en: "Equal are exactly those whose coordinates both match. Where the vector was drawn from plays no part in the check.",
      },
      options: [
        {
          id: "same-1",
          correct: true,
          label: {
            ru: "Дубль из угла кадра, смещение (−4, 3)",
            en: "A take from the corner of frame, displacement (−4, 3)",
          },
          why: {
            ru: "Равен. Обе координаты сошлись, а из какого угла его отложили — не важно.",
            en: "Equal. Both coordinates match, and which corner it was drawn from is irrelevant.",
          },
        },
        {
          id: "same-2",
          correct: true,
          label: {
            ru: "Дубль по центру, смещение (−4, 3)",
            en: "A take from the centre, displacement (−4, 3)",
          },
          why: {
            ru: "Тоже равен, и по той же причине. Два одинаковых вектора в разных местах кадра — обычное дело.",
            en: "Equal as well, for the same reason. Two identical vectors in different places on screen are perfectly ordinary.",
          },
        },
        {
          id: "swap",
          correct: false,
          label: { ru: "Смещение (3, −4)", en: "Displacement (3, −4)" },
          why: {
            ru: "Те же цифры, переставленные местами. Длина совпадает — обе по пять, — а направление другое: это уже не влево-вверх, а вправо-вниз.",
            en: "The same digits, swapped. The length matches — five either way — but the direction does not: this goes right and down, not left and up.",
          },
        },
        {
          id: "double",
          correct: false,
          label: { ru: "Смещение (−8, 6)", en: "Displacement (−8, 6)" },
          why: {
            ru: "Направление то же самое, а длина вдвое больше. Одного совпавшего свойства мало.",
            en: "Same direction, twice the length. One matching property is not enough.",
          },
        },
      ],
    },
  ],
  spare: {
    kind: "choice",
    id: "ravenstvo-spare",
    prompt: {
      ru: "Проще некуда: равны ли векторы (0, 7) и (7, 0)?",
      en: "As simple as it gets: are (0, 7) and (7, 0) equal?",
    },
    hint: {
      ru: "Сравнивают первую координату с первой, вторую со второй. Не набор цифр с набором цифр.",
      en: "You compare first with first, second with second. Not a bag of digits with a bag of digits.",
    },
    recap: {
      ru: "Один вектор ведёт вверх, другой вправо. Цифры те же, места разные — значит, векторы разные.",
      en: "One leads up, the other right. Same digits, different slots — different vectors.",
    },
    options: [
      {
        id: "no",
        correct: true,
        label: { ru: "Нет: первая координата не равна первой", en: "No: the first coordinates differ" },
        why: {
          ru: "Верно. Ноль против семёрки в первой позиции — этого уже достаточно.",
          en: "Correct. Zero against seven in the first slot settles it.",
        },
      },
      {
        id: "yes",
        correct: false,
        label: { ru: "Да: длины одинаковые", en: "Yes: the lengths are equal" },
        why: {
          ru: "Длины и правда по семь. Но координаты стоят на разных местах, а место координаты — это ось, вдоль которой она считается.",
          en: "The lengths really are seven each. But the coordinates sit in different slots, and a slot is the axis it counts along.",
        },
      },
    ],
  },
};
