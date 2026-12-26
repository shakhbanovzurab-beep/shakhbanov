/**
 * Сцены интерактивных блоков урока: расстановка стрелок, цели тренажёров и
 * шаги финальной задачи.
 *
 * Здесь только числа и координаты — ни одного React-компонента. Благодаря
 * этому каждую сцену можно проверить тестом: что ловушка на монтажном листе
 * действительно ловушка, что ответ финальной задачи сходится с геометрией из
 * `vectors.ts`, а не с тем, что автор про него думал.
 */

import type { Pt, Vec3 } from "./vectors";
import type { Text } from "./studio-lesson-model";

// --- Дубль ----------------------------------------------------------------

/** Половина стороны поля в первом блоке. */
export const TAKE_SPAN = 7;

/**
 * Три самолётика, с которых начинается урок.
 *
 * Их именно три и они стоят вразнобой: одна и та же команда, поданная всем
 * сразу, показывает свободный перенос быстрее любого объяснения. С двумя
 * совпадение выглядело бы случайностью, с четырьмя поле становится тесным.
 */
export const TAKE_STARTS: readonly Pt[] = [
  { x: -3, y: 1 },
  { x: -1, y: -3 },
  { x: 2, y: -1 },
];

export const TAKE_DEFAULT: Pt = { x: 3, y: 2 };

// --- Монтажный лист -------------------------------------------------------

/** Половина стороны карточки на монтажном листе. */
export const CUT_SPAN = 3;

/** Опорный дубль: с ним читатель сравнивает все остальные. */
export const CUT_REFERENCE: Pt = { x: 4, y: 2 };

export type Take = {
  readonly id: string;
  /** Откуда отложена стрелка на карточке: у равных дублей — намеренно разное. */
  readonly from: Pt;
  readonly move: Pt;
  /** Разбор карточки. Показывается после разбора всего листа. */
  readonly why: Text;
};

/**
 * Шесть карточек: два равных дубля и четыре подмены.
 *
 * Ловушки подобраны так, что у каждой совпадает ровно одна характеристика из
 * двух — та же длина при встречном направлении, то же направление при вдвое
 * меньшей длине, та же пара цифр в переставленном порядке. Глаз цепляется за
 * совпадение и достраивает остальное сам; именно это и надо поймать.
 */
export const CUT_TAKES: readonly Take[] = [
  {
    id: "equal-corner",
    from: { x: -3, y: -1 },
    move: { x: 4, y: 2 },
    why: {
      ru: "Равен опорному. Отложен из другого места листа — на равенство это не влияет никак.",
      en: "Equal to the reference. Drawn from a different spot on the sheet, which affects equality not at all.",
    },
  },
  {
    id: "reversed",
    from: { x: 2, y: 1 },
    move: { x: -4, y: -2 },
    why: {
      ru: "Та же длина, встречное направление. Обе координаты сменили знак — это разворот, а не перенос.",
      en: "Same length, opposite direction. Both coordinates flipped sign — that is a turn, not a shift.",
    },
  },
  {
    id: "swapped",
    from: { x: -1, y: -3 },
    move: { x: 2, y: 4 },
    why: {
      ru: "Цифры те же, места перепутаны. Длина совпала, направление — нет: вместо пологого полёта получился крутой.",
      en: "Same digits, wrong slots. The length matches, the direction does not: a shallow flight became a steep one.",
    },
  },
  {
    id: "equal-low",
    from: { x: -1, y: -2 },
    move: { x: 4, y: 2 },
    why: {
      ru: "Тоже равен. Два одинаковых вектора в разных углах листа — обычное дело, а не совпадение.",
      en: "Equal as well. Two identical vectors in different corners of the sheet are ordinary, not a coincidence.",
    },
  },
  {
    id: "half",
    from: { x: 0, y: -1 },
    move: { x: 2, y: 1 },
    why: {
      ru: "Направление в точности то же, а длина вдвое меньше. Одного совпавшего свойства мало.",
      en: "Exactly the same direction, half the length. One matching property is not enough.",
    },
  },
  {
    id: "almost",
    from: { x: -3, y: -2 },
    move: { x: 4, y: 3 },
    why: {
      ru: "Самая обидная карточка: по горизонтали сходится, по вертикали — нет. Совпасть должны обе координаты, а не большинство.",
      en: "The most annoying card: the horizontal matches, the vertical does not. Both coordinates must agree, not most of them.",
    },
  },
];

// --- Ключевые кадры -------------------------------------------------------

export const KEYS_SPAN = 7;

export const KEYS_START: Pt = { x: -4, y: 3 };
export const KEYS_END: Pt = { x: 2, y: -2 };

/** На сколько «сдвинуть оба кадра разом»: смещение остаётся прежним. */
export const KEYS_NUDGE: Pt = { x: 2, y: 2 };

// --- Скорость -------------------------------------------------------------

export const SPEED_SPAN = 8;

/**
 * Порог, за которым движение перестаёт читаться как движение.
 *
 * Число студийное, а не математическое: столько клеток самолётик успевает
 * пролететь за кадр, пока глаз ещё видит полёт, а не два разных положения.
 */
export const SPEED_LIMIT = 9;

export const SPEED_DEFAULT: Pt = { x: 4, y: 3 };

// --- Три вида -------------------------------------------------------------

export const VIEWS_SPAN = 5;

export type Target = { readonly at: Vec3; readonly note: Text };

/**
 * Задания трёхмерного блока.
 *
 * Первое собирается во всех трёх видах сразу, второе прячет ноль в первой
 * координате, третье кладёт вектор на ось целиком: в двух видах из трёх он
 * при этом вырождается в точку, и читателю приходится поверить числам, а не
 * картинке. Ради этого блок и стоит.
 */
export const VIEWS_TARGETS: readonly Target[] = [
  {
    at: { x: 3, y: -2, z: 4 },
    note: {
      ru: "Собрано. Обратите внимание: ни один из трёх видов не показал все три числа сразу — каждый показал ровно два.",
      en: "Done. Note that none of the three views showed all three numbers at once — each showed exactly two.",
    },
  },
  {
    at: { x: 0, y: 5, z: -3 },
    note: {
      ru: "Ноль в первой координате означает, что вектор целиком лежит в плоскости $yOz$. На виде сверху он при этом выглядит вполне живой стрелкой.",
      en: "A zero in the first coordinate means the vector lies wholly in the $yOz$ plane. On the top view it still looks like a perfectly lively arrow.",
    },
  },
  {
    at: { x: -4, y: 0, z: 0 },
    note: {
      ru: "Вектор лёг на ось $Ox$. В двух видах из трёх он выродился в точку — и это ровно та ситуация, когда читать координаты по картинке нельзя.",
      en: "The vector lies along the $Ox$ axis. In two views out of three it collapsed to a point — precisely the case where reading coordinates off the picture fails.",
    },
  },
];

// --- Сдача ----------------------------------------------------------------

export const FINAL_SPAN = 6;

/** Положение самолётика в двух кадрах, между которыми считают смещение. */
export const FINAL_FROM: Pt = { x: -5, y: 2 };
export const FINAL_TO: Pt = { x: 3, y: -4 };

/** На сколько кадров разрешено разбить перелёт в третьем шаге. */
export const FINAL_SPLIT = 2;

// --- Числа, на которых стоят задания ---------------------------------------

/**
 * Точки и векторы из условий заданий.
 *
 * Они вынесены сюда не ради красоты: тест пересчитывает по ним правильные
 * ответы и заодно проверяет, что в тексте условия стоят те же числа. Если
 * условие поправят, а ответ забудут — сборка упадёт.
 */
export const ADRES_A: Pt = { x: -3, y: 5 };
export const ADRES_B: Pt = { x: 2, y: -1 };
export const ADRES_C: Pt = { x: 1, y: 1 };
export const ADRES_D: Pt = { x: 6, y: 4 };

export const DLINA_V: Pt = { x: 9, y: -12 };
export const DLINA_SPARE: Pt = { x: -8, y: 6 };

/** Опорный вектор задания на равенство и его ловушки. */
export const RAVEN_REF: Pt = { x: -4, y: 3 };
export const RAVEN_SWAP: Pt = { x: 3, y: -4 };
export const RAVEN_DOUBLE: Pt = { x: -8, y: 6 };

/** Пара из задания про разворот: та же длина, встречное направление. */
export const TURN_A: Pt = { x: 6, y: -8 };
export const TURN_B: Pt = { x: -6, y: 8 };

/** Шаг, которым финальный перелёт укладывается в предел студии. */
export const FINAL_STEP: Pt = { x: 4, y: -3 };
