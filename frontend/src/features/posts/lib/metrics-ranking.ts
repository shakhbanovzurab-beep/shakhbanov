/** Метрики ранжирования по оценкам релевантности: precision и recall на k, RR, AP, DCG и NDCG. */

export type RankingScores = {
  readonly precision: number | null;
  readonly recall: number | null;
  readonly rr: number | null;
  readonly ap: number | null;
  readonly dcg: number;
  readonly idcg: number;
  readonly ndcg: number | null;
};

/**
 * Накопленная польза выдачи со скидкой на позицию.
 *
 * Берётся вариант с экспонентой, `(2^rel − 1)`: он принят в поиске и в
 * соревнованиях и растёт быстрее степени релевантности, а значит наказывает
 * за то, что самый нужный документ ушёл вниз. Линейный вариант, `rel`,
 * встречается в старых работах и даёт другие числа на тех же данных — это
 * ровно тот случай, когда «NDCG» без указания варианта несравним с «NDCG».
 */
export function dcg(grades: readonly number[], k: number): number {
  let sum = 0;
  const limit = Math.min(k, grades.length);
  for (let i = 0; i < limit; i += 1) {
    sum += (2 ** grades[i] - 1) / Math.log2(i + 2);
  }
  return sum;
}

/**
 * Метрики ранжирования по выдаче, упорядоченной сверху вниз.
 *
 * `grades` — степень релевантности каждого документа выдачи на его месте,
 * `relevant` — сколько релевантных документов есть в коллекции вообще.
 * Второе число приходится задавать отдельно: полнота спрашивает про то, чего
 * в выдаче нет, и из самой выдачи этого не узнать.
 */
export function rank(grades: readonly number[], k: number, relevant: number): RankingScores {
  const top = grades.slice(0, k);
  const hits = top.filter((grade) => grade > 0).length;
  const firstHit = grades.findIndex((grade) => grade > 0);

  // AP@k делится на min(R, k): при k меньше числа релевантных документов
  // деление на R не даёт дотянуться до единицы даже идеальной выдаче.
  const divisor = Math.min(relevant, k);
  let precisionSum = 0;
  let found = 0;
  for (let i = 0; i < top.length; i += 1) {
    if (top[i] > 0) {
      found += 1;
      precisionSum += found / (i + 1);
    }
  }

  const ideal = [...grades].sort((a, b) => b - a);
  const gain = dcg(top, k);
  const best = dcg(ideal, k);

  return {
    precision: k === 0 ? null : hits / k,
    recall: relevant === 0 ? null : hits / relevant,
    rr: firstHit === -1 ? 0 : 1 / (firstHit + 1),
    ap: divisor === 0 ? null : precisionSum / divisor,
    dcg: gain,
    idcg: best,
    ndcg: best === 0 ? null : gain / best,
  };
}
