/** Урок «Понятие вектора», блок: сдача — финальная задача урока. */

import type { Block } from "../studio-lesson-model";

/**
 * Финальная задача: один перелёт, в котором сходится весь урок.
 *
 * Она намеренно не набор вопросов. Читателю приходится снять смещение по двум
 * кадрам, посчитать его длину, упереться в производственный предел и найти
 * выход, который сохраняет итог, но меняет вектор, — а потом объяснить, почему
 * это не одно и то же. Последний шаг и есть проверка понимания: три предыдущих
 * можно закрыть арифметикой, четвёртый — нет.
 */
export const BOSS: Block = {
  id: "boss",
  title: { ru: "Сдача", en: "Delivery" },
  items: [
    {
      kind: "number",
      id: "boss-move",
      prompt: {
        ru: "Смена кончается. В 61-м кадре самолётик стоит в (−5, 2), в 62-м он обязан оказаться в (3, −4). Снимите смещение с монтажного листа.",
        en: "The shift is ending. In frame 61 the plane sits at (−5, 2); in frame 62 it must be at (3, −4). Read the displacement off the sheet.",
      },
      hint: {
        ru: "Конец минус начало, по каждой оси отдельно. По горизонтали: 3 − (−5).",
        en: "End minus start, one axis at a time. Horizontally: 3 − (−5).",
      },
      recap: {
        ru: "(8, −6). Восемь клеток вправо и шесть вниз.",
        en: "(8, −6). Eight cells right and six down.",
      },
      slots: [
        { label: { ru: "по оси x", en: "along x" }, value: 8 },
        { label: { ru: "по оси y", en: "along y" }, value: -6 },
      ],
      miss: {
        ru: "Нет. Вычитается начало из конца, и минус перед отрицательным числом даёт плюс: 3 − (−5) — это восемь.",
        en: "No. Start is subtracted from end, and a minus before a negative turns into a plus: 3 − (−5) is eight.",
      },
    },
    {
      kind: "number",
      id: "boss-length",
      prompt: {
        ru: "Теперь длина этого смещения. Корень извлекается нацело.",
        en: "Now the length of that displacement. The root is exact.",
      },
      hint: {
        ru: "√(64 + 36).",
        en: "√(64 + 36).",
      },
      recap: {
        ru: "Десять клеток за кадр. Предел студии — девять, и мы его только что перешли.",
        en: "Ten cells per frame. The studio limit is nine, and we have just crossed it.",
      },
      slots: [{ label: { ru: "длина", en: "length" }, value: 10 }],
      miss: {
        ru: "Пока нет. Обе координаты в квадрат, сложить, извлечь корень — знак минус при этом исчезает.",
        en: "Not yet. Square both coordinates, add, take the root — the minus disappears on the way.",
      },
    },
    {
      kind: "choice",
      id: "boss-split",
      prompt: {
        ru: "Десять больше девяти: на экране это будет рябить. Самолётик обязан оказаться там же, но лететь спокойно. Что вписать в «КАДР-7»?",
        en: "Ten exceeds nine: on screen that strobes. The plane must still end up in the same place, but fly calmly. What goes into KADR-7?",
      },
      hint: {
        ru: "Разрешено занять два кадра вместо одного. Значит, нужно смещение, которое, выполненное дважды, даёт (8, −6).",
        en: "You are allowed two frames instead of one. So you need a displacement that, performed twice, gives (8, −6).",
      },
      recap: {
        ru: "Два кадра по (4, −3). Длина каждого — пять, это вдвое меньше предела, а итог тот же самый.",
        en: "Two frames of (4, −3). Each is five long, well inside the limit, and the total is unchanged.",
      },
      options: [
        {
          id: "half",
          correct: true,
          label: { ru: "Два кадра по (4, −3)", en: "Two frames of (4, −3)" },
          why: {
            ru: "Да. Дважды по (4, −3) складывается ровно в (8, −6), а длина каждого шага — пять. Рябить нечему.",
            en: "Yes. Twice (4, −3) adds up to exactly (8, −6), and each step is five long. Nothing to strobe.",
          },
        },
        {
          id: "twice",
          correct: false,
          label: { ru: "Два кадра по (8, −6)", en: "Two frames of (8, −6)" },
          why: {
            ru: "Итог удвоится: самолётик улетит в (11, −10) и вылетит из кадра. Да и каждый шаг остался длиной десять — рябь никуда не делась.",
            en: "That doubles the result: the plane lands at (11, −10), off screen. And each step is still ten long — the strobing is untouched.",
          },
        },
        {
          id: "once",
          correct: false,
          label: { ru: "Один кадр (4, −3)", en: "One frame of (4, −3)" },
          why: {
            ru: "Спокойно, но недолетит: окажется в (−1, −1), на полпути. Половина смещения — это половина пути, а не тот же путь помедленнее.",
            en: "Calm, but short: it stops at (−1, −1), halfway. Half the displacement is half the journey, not the same journey taken slower.",
          },
        },
        {
          id: "back",
          correct: false,
          label: { ru: "Два кадра по (−4, 3)", en: "Two frames of (−4, 3)" },
          why: {
            ru: "Длина подходящая, знаки перевёрнуты: самолётик уедет в (−13, 8), то есть ровно в противоположную сторону. Длину проверили, направление — нет.",
            en: "The length fits, the signs are flipped: the plane ends at (−13, 8), the exact opposite way. Length checked, direction not.",
          },
        },
      ],
    },
    {
      kind: "choice",
      id: "boss-why",
      prompt: {
        ru: "Последнее, и это уже не арифметика. Рита спрашивает: почему (4, −3), выполненное дважды, — законная замена (8, −6), хотя это не равные векторы?",
        en: "Last one, and it is no longer arithmetic. Rita asks: why is (4, −3) done twice a lawful replacement for (8, −6), when they are not equal vectors?",
      },
      hint: {
        ru: "Сравните два вопроса: «равны ли эти векторы» и «совпадает ли то, куда самолётик попадёт в итоге».",
        en: "Compare two questions: «are these vectors equal» and «does the plane end up in the same place».",
      },
      recap: {
        ru: "Равенство векторов и совпадение итога — разные вопросы. (4, −3) ≠ (8, −6), но два шага по (4, −3) приводят туда же, куда один шаг по (8, −6).",
        en: "Vector equality and matching outcome are different questions. (4, −3) ≠ (8, −6), yet two steps of (4, −3) land where one step of (8, −6) lands.",
      },
      options: [
        {
          id: "sum",
          correct: true,
          label: {
            ru: "Векторы разные, но два шага по (4, −3) приводят туда же, куда один по (8, −6)",
            en: "The vectors differ, but two steps of (4, −3) land where one step of (8, −6) lands",
          },
          why: {
            ru: "Именно. Равенство векторов — это про сами векторы: у (4, −3) и (8, −6) не совпадают ни координаты, ни длина. А замена законна потому, что нас просили сохранить итог перелёта, а не сам вектор. Два разных вопроса, и путать их дороже всего.",
            en: "Exactly. Vector equality is about the vectors themselves: (4, −3) and (8, −6) share neither coordinates nor length. The swap is lawful because we were asked to preserve the destination, not the vector. Two different questions, and confusing them is the costliest mistake here.",
          },
        },
        {
          id: "equal",
          correct: false,
          label: {
            ru: "Потому что (4, −3) и (8, −6) на самом деле равны: у них одно направление",
            en: "Because (4, −3) and (8, −6) really are equal: they share a direction",
          },
          why: {
            ru: "Направление у них и правда одно, и это делает их похожими, а не равными. Длины пять и десять — значит, векторы разные. Замена работает не поэтому.",
            en: "They do share a direction, and that makes them similar, not equal. Lengths of five and ten mean different vectors. That is not why the swap works.",
          },
        },
        {
          id: "small",
          correct: false,
          label: {
            ru: "Потому что маленькие векторы всегда можно заменять большими",
            en: "Because small vectors can always replace large ones",
          },
          why: {
            ru: "Такого правила нет. Заменить удалось конкретно эти два, потому что (8, −6) — это ровно два раза по (4, −3). С (5, −3) ничего бы не вышло.",
            en: "No such rule exists. These two worked because (8, −6) is exactly two of (4, −3). With (5, −3) nothing would have worked.",
          },
        },
        {
          id: "length",
          correct: false,
          label: {
            ru: "Потому что важна только длина, а она в сумме сходится",
            en: "Because only the length matters, and the lengths add up",
          },
          why: {
            ru: "Длины как раз не сходятся: пять плюс пять — это десять только потому, что оба шага в одну сторону. Пойди они под углом, сумма длин осталась бы десять, а самолётик оказался бы совсем не там.",
            en: "The lengths do not add up in general: five plus five is ten only because both steps go the same way. Angle them apart and the lengths still total ten while the plane ends up somewhere else entirely.",
          },
        },
      ],
    },
  ],
};
