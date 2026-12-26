"use client";

import { useId, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { percent, show } from "../../../lib/metrics";
import { rank } from "../../../lib/metrics-ranking";
import { Board, Cell, Controls, Presets, Readout, Slider, Stage, Verdict } from "../parts";

/**
 * Выдача поиска, которую читатель переставляет руками.
 *
 * Что здесь понятно только через взаимодействие: Precision@K не различает
 * порядок внутри верхушки, а NDCG различает. Достаточно поменять местами
 * первый и второй результат — половина табло не шелохнётся, а половина
 * изменится. Из текста это утверждение звучит как оговорка; здесь оно
 * происходит на глазах.
 */

type Doc = { readonly id: string; readonly grade: number; readonly ru: string; readonly en: string };

/**
 * Восемь результатов по запросу «метрики классификации».
 *
 * Оценки градуированные, от 0 до 3: ранжирование почти всегда работает с
 * градациями, а не с «подходит / не подходит», и NDCG существует именно
 * поэтому. Бинарные метрики ниже считают релевантным всё, что выше нуля.
 */
const DOCS: readonly Doc[] = [
  { id: "sklearn", grade: 3, ru: "Документация sklearn.metrics", en: "sklearn.metrics documentation" },
  { id: "guide", grade: 3, ru: "Разбор метрик классификации с формулами", en: "Classification metrics explained" },
  { id: "cheat", grade: 2, ru: "Шпаргалка: precision и recall", en: "Cheat sheet: precision and recall" },
  { id: "video", grade: 2, ru: "Видео: метрики за пять минут", en: "Video: metrics in five minutes" },
  { id: "forum", grade: 1, ru: "Форум: почему у меня accuracy 99 %", en: "Forum: why is my accuracy 99%" },
  { id: "ads", grade: 0, ru: "Реклама курса по Data Science", en: "Data Science course ad" },
  { id: "sport", grade: 0, ru: "Метрики в спортивной аналитике", en: "Metrics in sports analytics" },
  { id: "old", grade: 0, ru: "Пост 2011 года с битыми картинками", en: "A 2011 post with broken images" },
];

const BY_ID = new Map(DOCS.map((doc) => [doc.id, doc]));

/** Сколько релевантных документов есть в коллекции вообще. */
const RELEVANT = DOCS.filter((doc) => doc.grade > 0).length;

type Arrangement = "typical" | "ideal" | "buried" | "lucky";

const ORDERS: Record<Arrangement, readonly string[]> = {
  // Обычная выдача: наверху реклама, хорошее вперемешку.
  typical: ["ads", "cheat", "sklearn", "sport", "forum", "guide", "old", "video"],
  ideal: ["sklearn", "guide", "cheat", "video", "forum", "ads", "sport", "old"],
  // Всё нужное есть, но ниже пятого места.
  buried: ["ads", "sport", "old", "forum", "sklearn", "guide", "cheat", "video"],
  // Один точный ответ сверху, остальное мимо.
  lucky: ["guide", "ads", "sport", "old", "sklearn", "cheat", "video", "forum"],
};

const TEXT = {
  ru: {
    arrangement: "Выдача",
    typical: "Обычная",
    ideal: "Идеальная",
    buried: "Нужное внизу",
    lucky: "Один точный ответ",
    k: "Глубина выдачи (K)",
    up: "Поднять",
    down: "Опустить",
    grade: "Релевантность",
    gain: "вклад в DCG",
    precision: "Precision@K",
    recall: "Recall@K",
    rr: "RR (вклад в MRR)",
    ap: "AP@K",
    dcg: "DCG@K",
    idcg: "IDCG@K",
    ndcg: "NDCG@K",
    precisionHint: "доля релевантных в верхушке",
    recallHint: `от ${RELEVANT} релевантных в коллекции`,
    rrHint: "1 / место первого релевантного",
    apHint: "средняя точность по релевантным",
    dcgHint: "(2^rel − 1) / log₂(позиция+1)",
    ndcgHint: "DCG / IDCG",
    figure: "Список результатов выдачи с оценками релевантности",
    verdictIdeal:
      "Идеальный порядок: NDCG равна единице по определению — DCG совпала с лучшей возможной. Поставьте теперь K = 3. Precision@3 останется стопроцентной, а Recall@3 упадёт до 60 %: две метрики, которые обе называют «долей релевантных», считают долю от разного — первая от мест в выдаче, вторая от всей коллекции.",
    verdictBuried:
      "Всё нужное в выдаче есть, но ниже пятого места. Recall@K при большом K это прощает, NDCG и MRR — нет: они знают не только что документ найден, а где именно.",
    verdictLucky:
      "Один точный ответ на первом месте. RR равен единице — для навигационного запроса этого достаточно, и MRR тут честнее NDCG. Для запроса, где читателю нужна подборка, тот же порядок плох.",
    verdictTypical:
      "Переставьте два верхних результата. Precision@K и Recall@K не изменятся — они считают попадания, а не места. NDCG изменится сразу: логарифмическая скидка на позицию именно для этого и нужна.",
  },
  en: {
    arrangement: "Result list",
    typical: "Typical",
    ideal: "Ideal",
    buried: "Good stuff buried",
    lucky: "One exact answer",
    k: "Cut-off (K)",
    up: "Move up",
    down: "Move down",
    grade: "Relevance",
    gain: "DCG contribution",
    precision: "Precision@K",
    recall: "Recall@K",
    rr: "RR (contributes to MRR)",
    ap: "AP@K",
    dcg: "DCG@K",
    idcg: "IDCG@K",
    ndcg: "NDCG@K",
    precisionHint: "share of relevant in the top",
    recallHint: `out of ${RELEVANT} relevant in the collection`,
    rrHint: "1 / rank of the first relevant",
    apHint: "mean precision over relevant hits",
    dcgHint: "(2^rel − 1) / log₂(rank+1)",
    ndcgHint: "DCG / IDCG",
    figure: "Result list with relevance grades",
    verdictIdeal:
      "Ideal order: NDCG is one by definition — DCG matched the best possible. Now set K = 3. Precision@3 stays at one hundred percent while Recall@3 drops to 60 %: two metrics both called a share of relevant documents divide by different things — one by the slots in the list, the other by the whole collection.",
    verdictBuried:
      "Everything useful is in the list, but below rank five. Recall@K with a large K forgives that; NDCG and MRR do not — they know not only that a document was found but where.",
    verdictLucky:
      "One exact answer at the top. RR is one — enough for a navigational query, and MRR is more honest than NDCG here. For a query where the reader needs a set, the same order is poor.",
    verdictTypical:
      "Swap the top two results. Precision@K and Recall@K will not move — they count hits, not positions. NDCG moves at once: the logarithmic position discount exists for exactly this.",
  },
} as const;

const ARRANGEMENTS: readonly Arrangement[] = ["typical", "ideal", "buried", "lucky"];

/** Перестановка соседей: возвращает новый порядок, исходный не трогает. */
function swap(order: readonly string[], from: number, to: number): string[] {
  const next = [...order];
  [next[from], next[to]] = [next[to], next[from]];
  return next;
}

export function RankingBoard({ locale }: { locale: Locale }) {
  const t = TEXT[locale];
  const ids = useId();
  const [arrangement, setArrangement] = useState<Arrangement | null>("typical");
  const [order, setOrder] = useState<readonly string[]>(ORDERS.typical);
  const [k, setK] = useState(5);

  const docs = order.map((id) => BY_ID.get(id) ?? DOCS[0]);
  const grades = docs.map((doc) => doc.grade);
  const scores = rank(grades, k, RELEVANT);

  const move = (from: number, to: number) => {
    setArrangement(null);
    setOrder((current) => swap(current, from, to));
  };

  const note =
    arrangement === "ideal"
      ? "verdictIdeal"
      : arrangement === "buried"
        ? "verdictBuried"
        : arrangement === "lucky"
          ? "verdictLucky"
          : "verdictTypical";

  return (
    <Board>
      <Stage>
        <ol className="mtb-serp" aria-label={t.figure}>
          {docs.map((doc, index) => (
            <li key={doc.id} data-cut={index >= k ? "" : undefined} data-grade={doc.grade}>
              <span className="mtb-serp-rank">{index + 1}</span>
              <span className="mtb-serp-title">{doc[locale]}</span>
              <span className="mtb-serp-grade" title={t.grade}>
                {doc.grade}
              </span>
              <span className="mtb-serp-gain" title={t.gain}>
                {index < k ? ((2 ** doc.grade - 1) / Math.log2(index + 2)).toFixed(2) : "—"}
              </span>
              <span className="mtb-serp-move">
                <button
                  type="button"
                  aria-label={`${t.up}: ${doc[locale]}`}
                  disabled={index === 0}
                  onClick={() => move(index, index - 1)}
                >
                  ↑
                </button>
                <button
                  type="button"
                  aria-label={`${t.down}: ${doc[locale]}`}
                  disabled={index === docs.length - 1}
                  onClick={() => move(index, index + 1)}
                >
                  ↓
                </button>
              </span>
            </li>
          ))}
        </ol>
      </Stage>

      <Controls>
        <Presets
          label={t.arrangement}
          active={arrangement}
          options={ARRANGEMENTS.map((id) => ({ id, title: t[id] }))}
          onPick={(id) => {
            setArrangement(id);
            setOrder(ORDERS[id]);
          }}
        />
        <Slider
          id={`${ids}-k`}
          label={t.k}
          value={k}
          display={String(k)}
          min={1}
          max={DOCS.length}
          step={1}
          onChange={setK}
        />
      </Controls>

      <Readout>
        <Cell label={t.precision} value={percent(scores.precision)} hint={t.precisionHint} />
        <Cell label={t.recall} value={percent(scores.recall)} hint={t.recallHint} />
        <Cell label={t.rr} value={show(scores.rr)} hint={t.rrHint} />
        <Cell label={t.ap} value={show(scores.ap)} hint={t.apHint} />
        <Cell label={t.dcg} value={show(scores.dcg, 2)} hint={t.dcgHint} />
        <Cell label={t.idcg} value={show(scores.idcg, 2)} />
        <Cell label={t.ndcg} value={show(scores.ndcg)} hint={t.ndcgHint} tone="lead" />
      </Readout>

      <Verdict tone={arrangement === "ideal" ? "good" : "warn"}>{t[note]}</Verdict>
    </Board>
  );
}
