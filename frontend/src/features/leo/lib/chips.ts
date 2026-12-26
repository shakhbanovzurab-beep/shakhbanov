/**
 * Подсказки под полем ввода.
 *
 * Четыре неизменных чипа быстро становятся частью рамки: их перестают
 * замечать уже на второй день, и панель выглядит одинаково у всех. Набор
 * выбирается заново каждые сутки и у каждого читателя свой — так подсказка
 * снова читается как предложение, а заодно показывает, что Leo умеет больше
 * четырёх вещей.
 *
 * Выбор детерминированный: одна и та же пара «браузер + день» даёт один и тот
 * же набор. Случайный выбор на каждый рендер менял бы чипы под рукой у
 * читателя — ровно в тот момент, когда он в них целится.
 *
 * У подсказки две стороны. На кнопке — короткая надпись: она обязана
 * умещаться в строку, а места в половине панели немного. Отправляется же
 * полный вопрос: Leo не знает, какая статья открыта — контекст страницы до
 * него не доходит, — поэтому «разбери формулу» или «покажи пример кода» ему
 * не на чем выполнить. Каждый вопрос сформулирован так, чтобы на него можно
 * было ответить, ничего не додумывая: либо это вопрос про блог, где работает
 * поиск по материалам, либо разбор темы, который Leo делает своими знаниями.
 */

/** Подсказка: надпись на кнопке и вопрос, который уходит Leo. */
export type Chip = { label: string; ask: string };

import type { Locale } from "@/shared/api/types";

import { getVisitorId } from "./visitor-id";

/** Сколько подсказок показывается разом. */
export const CHIP_COUNT = 4;

const POOL: Record<Locale, readonly Chip[]> = {
  ru: [
    {
      label: "С чего начать",
      ask: "С чего начать читать этот блог? Подбери первые материалы и объясни, в каком порядке их читать.",
    },
    {
      label: "О чём блог",
      ask: "О чём этот блог и какие темы в нём разбираются? Приведи примеры материалов.",
    },
    {
      label: "Свежие статьи",
      ask: "Какие материалы появились в блоге последними? Коротко о каждом.",
    },
    {
      label: "Прогнозы",
      ask: "Что в блоге есть про временные ряды и прогнозирование? Собери подборку с коротким описанием каждого материала.",
    },
    {
      label: "Что почитать",
      ask: "Что почитать в этом блоге, если хочется разобраться в машинном обучении? Собери подборку из нескольких материалов.",
    },
    {
      label: "Про Python",
      ask: "Какие материалы блога учат работать с Python? Собери подборку с коротким описанием.",
    },
    {
      label: "Объясни STL",
      ask: "Объясни STL-разложение временного ряда: зачем оно нужно, как устроено, и покажи пример на Python.",
    },
    {
      label: "A/B-тест",
      ask: "Как устроен A/B-тест: гипотезы, размер выборки, как читать результат? Формулы приведи в TeX.",
    },
    {
      label: "Бустинг",
      ask: "В чём разница между бэггингом и бустингом? Сравни их таблицей и скажи, когда что выбирать.",
    },
    {
      label: "Метрики ML",
      ask: "Какие метрики выбирать для классификации и когда именно? Сравни precision, recall, F1 и ROC-AUC таблицей.",
    },
    {
      label: "Валидация",
      ask: "Как правильно делать кросс-валидацию и какие ошибки в ней встречаются чаще всего? Покажи пример на Python.",
    },
    {
      label: "Теорема Байеса",
      ask: "Объясни формулу Байеса и покажи на конкретном примере, как ей пользоваться.",
    },
    {
      label: "Регуляризация",
      ask: "Зачем нужна регуляризация, чем L1 отличается от L2 и когда что выбирать? Формулы приведи в TeX.",
    },
    {
      label: "Окна в SQL",
      ask: "Объясни оконные функции в SQL и покажи пример запроса с пояснением каждой части.",
    },
    {
      label: "Про pandas",
      ask: "Покажи разбор данных на pandas: загрузка, группировка, агрегация — с пояснением каждого шага.",
    },
    {
      label: "Переобучение",
      ask: "Что такое переобучение, как его заметить и как с ним бороться? Приведи практические приёмы.",
    },
  ],
  en: [
    {
      label: "Where to start",
      ask: "Where should I start reading this blog? Pick the first posts and explain the order.",
    },
    {
      label: "About the blog",
      ask: "What is this blog about and which topics does it cover? Give examples of posts.",
    },
    {
      label: "Latest posts",
      ask: "Which posts were published most recently? A line about each of them.",
    },
    {
      label: "Forecasting",
      ask: "What does the blog have on time series and forecasting? Put together a reading list with a line about each post.",
    },
    {
      label: "What to read",
      ask: "What should I read here to get into machine learning? Put together a list of a few posts.",
    },
    {
      label: "About Python",
      ask: "Which posts teach practical Python? Put together a reading list with a short description.",
    },
    {
      label: "Explain STL",
      ask: "Explain STL decomposition of a time series: what it is for, how it works, and show a Python example.",
    },
    {
      label: "A/B testing",
      ask: "How does an A/B test work: hypotheses, sample size, reading the result? Give the formulas in TeX.",
    },
    {
      label: "Boosting",
      ask: "What is the difference between bagging and boosting? Compare them in a table and say when to pick which.",
    },
    {
      label: "ML metrics",
      ask: "Which metrics should I use for classification, and exactly when? Compare precision, recall, F1 and ROC-AUC in a table.",
    },
    {
      label: "Validation",
      ask: "How do I do cross-validation properly, and which mistakes are the most common? Show a Python example.",
    },
    {
      label: "Bayes theorem",
      ask: "Explain Bayes' theorem and show on a concrete example how to use it.",
    },
    {
      label: "Regularisation",
      ask: "Why is regularisation needed, how do L1 and L2 differ and when do I pick which? Give the formulas in TeX.",
    },
    {
      label: "SQL windows",
      ask: "Explain window functions in SQL and show an example query with each part explained.",
    },
    {
      label: "About pandas",
      ask: "Show a data walkthrough in pandas: loading, grouping, aggregation — with every step explained.",
    },
    {
      label: "Overfitting",
      ask: "What is overfitting, how do I spot it and how do I fight it? Give practical techniques.",
    },
  ],
};

/** Пустой набор: на сервере нет ни хранилища, ни часов читателя. */
const NONE: Chip[] = [];

let cached: { key: string; chips: Chip[] } | null = null;

/**
 * Набор подсказок на сегодня для этого браузера.
 *
 * Вызывается только на клиенте: идентификатор лежит в localStorage, а дата
 * берётся местная — день у читателя кончается тогда же, когда у его часов.
 *
 * Результат запоминается: снимок внешнего источника сравнивается по ссылке,
 * и новый массив на каждый рендер выглядел бы как изменение.
 */
export function dailyChips(locale: Locale): Chip[] {
  const key = `${locale}:${today()}:${getVisitorId()}`;
  if (cached?.key !== key) {
    cached = { key, chips: draw(POOL[locale], hash(key), CHIP_COUNT) };
  }
  return cached.chips;
}

/** Снимок для сервера: до гидратации подсказок нет. */
export function noChips(): Chip[] {
  return NONE;
}

/** Подписка на изменения: пока вкладка открыта, набор тот же. */
export function subscribeChips(): () => void {
  return () => {};
}

/** Сегодняшняя дата в местном поясе, ГГГГ-ММ-ДД. */
function today(): string {
  const now = new Date();
  const month = `${now.getMonth() + 1}`.padStart(2, "0");
  const day = `${now.getDate()}`.padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

/** FNV-1a: из строки нужно одно стабильное 32-битное число. */
function hash(value: string): number {
  let result = 0x811c9dc5;
  for (let index = 0; index < value.length; index += 1) {
    result ^= value.charCodeAt(index);
    result = Math.imul(result, 0x01000193);
  }
  return result >>> 0;
}

/** mulberry32: короткий генератор с равномерным распределением. */
function random(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let drawn = Math.imul(state ^ (state >>> 15), 1 | state);
    drawn = (drawn + Math.imul(drawn ^ (drawn >>> 7), 61 | drawn)) ^ drawn;
    return ((drawn ^ (drawn >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Первые `count` элементов перемешанного пула.
 *
 * Перемешивание Фишера — Йетса, но только на нужную длину: повторов в наборе
 * не будет, а тасовать весь список ради четырёх чипов незачем.
 */
function draw(pool: readonly Chip[], seed: number, count: number): Chip[] {
  const items = [...pool];
  const next = random(seed);
  const size = Math.min(count, items.length);

  for (let index = 0; index < size; index += 1) {
    const swap = index + Math.floor(next() * (items.length - index));
    [items[index], items[swap]] = [items[swap], items[index]];
  }

  return items.slice(0, size);
}
