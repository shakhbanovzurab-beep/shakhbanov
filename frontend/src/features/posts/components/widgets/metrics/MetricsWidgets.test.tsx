import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ConfusionBoard } from "./ConfusionBoard";
import { RankingBoard } from "./RankingBoard";
import { RegressionBoard } from "./RegressionBoard";
import { ThresholdBoard } from "./ThresholdBoard";

/**
 * Доски о метриках с точки зрения читателя.
 *
 * Формулы проверяются отдельно, в `lib/metrics.test.ts`. Здесь проверяется
 * другое: что ручка соединена с табло и что именно та закономерность, ради
 * которой блок поставлен в статью, действительно происходит при нажатии.
 * Блок, где ползунок не меняет ничего, хуже отсутствующего: читатель решит,
 * что метрика к этому и правда безразлична.
 */

afterEach(cleanup);

/** Значение ячейки табло по её подписи. */
function readout(label: string): string {
  const term = screen.getAllByText(label).find((node) => node.tagName === "DT");
  if (term === undefined) throw new Error(`нет ячейки «${label}»`);
  const value = term.nextElementSibling;
  if (value === null) throw new Error(`у ячейки «${label}» нет значения`);
  return value.textContent ?? "";
}

/** Сдвинуть ползунок с подписью, начинающейся на `label`. */
function slide(label: string | RegExp, value: number): void {
  const sliders = screen.getAllByRole("slider");
  const target = sliders.find((node) => {
    const text = node.parentElement?.textContent ?? "";
    return typeof label === "string" ? text.includes(label) : label.test(text);
  });
  if (target === undefined) throw new Error(`нет ползунка «${String(label)}»`);
  fireEvent.change(target, { target: { value: String(value) } });
}

describe("матрица ошибок", () => {
  it("пересчитывает табло от правки одной клетки", () => {
    render(<ConfusionBoard locale="ru" />);
    expect(readout("Recall (TPR)")).toBe("90.0%");

    const fn = screen.getByLabelText("FN · пропущенные");
    fireEvent.change(fn, { target: { value: "90" } });
    // Половина больных теперь пропущена: TP=90, FN=90.
    expect(readout("Recall (TPR)")).toBe("50.0%");
  });

  it("показывает прочерк вместо точности у модели-константы", () => {
    render(<ConfusionBoard locale="ru" />);
    fireEvent.click(screen.getByText("Модель-константа"));

    expect(readout("Accuracy")).toBe("99.0%");
    expect(readout("Precision")).toBe("—");
    expect(readout("F1")).toBe("—");
    expect(readout("MCC")).toBe("—");
    expect(screen.getByRole("status").textContent).toContain("не назвала положительным никого");
  });

  it("роняет точность от одной только редкости, не трогая полноту", () => {
    render(<ConfusionBoard locale="ru" />);
    fireEvent.click(screen.getByText("Скрининг редкой болезни"));
    // Тест ловит 90 % больных и ошибается на 10 % здоровых — и всё равно
    // ошибается чаще, чем попадает.
    expect(readout("Recall (TPR)")).toBe("90.0%");
    expect(readout("Specificity (TNR)")).toBe("90.0%");
    expect(readout("Precision")).toBe("8.3%");
  });

  it("сдвигает F-меру в сторону полноты ползунком беты", () => {
    render(<ConfusionBoard locale="ru" />);
    fireEvent.click(screen.getByText("Антифрод"));
    const f1 = Number(readout("F1"));

    slide("β в F-мере", 3);
    // Полнота здесь выше точности, значит F₃ обязана быть выше F₁.
    expect(Number(readout("F3.0"))).toBeGreaterThan(f1);

    slide("β в F-мере", 0.3);
    expect(Number(readout("F0.3"))).toBeLessThan(f1);
  });

  it("не принимает отрицательное число в клетке матрицы", () => {
    render(<ConfusionBoard locale="ru" />);
    fireEvent.change(screen.getByLabelText("TP · верно пойманные"), { target: { value: "-5" } });
    expect(readout("Precision")).toBe("0.0%");
  });
});

describe("порог, ROC и PR", () => {
  it("разводит точность и полноту движением порога", () => {
    render(<ThresholdBoard locale="ru" />);

    slide("Порог", 0.9);
    const strictPrecision = Number.parseFloat(readout("Precision"));
    const strictRecall = Number.parseFloat(readout("Recall"));

    slide("Порог", 0.1);
    const loosePrecision = Number.parseFloat(readout("Precision"));
    const looseRecall = Number.parseFloat(readout("Recall"));

    expect(strictPrecision).toBeGreaterThan(loosePrecision);
    expect(looseRecall).toBeGreaterThan(strictRecall);
  });

  it("оставляет ROC-AUC и AP на месте при движении порога", () => {
    render(<ThresholdBoard locale="ru" />);
    const auc = readout("ROC-AUC");
    const ap = readout("PR-AUC (AP)");

    slide("Порог", 0.05);
    expect(readout("ROC-AUC")).toBe(auc);
    expect(readout("PR-AUC (AP)")).toBe(ap);
  });

  it("роняет AP вслед за долей положительных, почти не трогая ROC-AUC", () => {
    render(<ThresholdBoard locale="ru" />);
    slide("Доля положительных", 0.4);
    const richAuc = Number(readout("ROC-AUC"));
    const richAp = Number(readout("PR-AUC (AP)"));

    slide("Доля положительных", 0.02);
    const rareAuc = Number(readout("ROC-AUC"));
    const rareAp = Number(readout("PR-AUC (AP)"));

    // Вся суть блока: одна площадь почти не заметила перекоса, вторая рухнула.
    expect(Math.abs(rareAuc - richAuc)).toBeLessThan(0.1);
    expect(rareAp).toBeLessThan(richAp / 2);
  });

  it("предупреждает, что порог бесполезен у неразличающей модели", () => {
    render(<ThresholdBoard locale="ru" />);
    slide("Различающая способность", 0);
    expect(screen.getByRole("status").textContent).toContain("Распределения баллов слиты");
  });
});

describe("ошибки регрессии", () => {
  it("разводит MAE, RMSE и MedAE одним выбросом", () => {
    render(<RegressionBoard locale="ru" />);
    const cleanMedae = Number(readout("MedAE"));

    slide("Выброс", 110);
    const mae = Number(readout("MAE"));
    const rmse = Number(readout("RMSE"));
    expect(rmse).toBeGreaterThan(mae);
    // Медиана к выбросу устойчива — но под МНК прямая уехала целиком,
    // и MedAE это показывает.
    expect(Number(readout("MedAE"))).toBeGreaterThan(cleanMedae);
  });

  it("оставляет прямую на месте, когда учили модулю ошибки", () => {
    render(<RegressionBoard locale="ru" />);
    slide("Выброс", 110);
    const squaresMedae = Number(readout("MedAE"));

    fireEvent.click(screen.getByText("Модулю ошибки (MAE)"));
    const absoluteMedae = Number(readout("MedAE"));

    expect(absoluteMedae).toBeLessThan(squaresMedae);
    // MSE при этом обязана вырасти: под неё уже не подгоняли.
    expect(screen.getByRole("status").textContent).toContain("выброс проигнорировал");
  });

  it("считает MAPE и RMSLE на неотрицательных данных", () => {
    render(<RegressionBoard locale="ru" />);
    expect(readout("MAPE")).not.toContain("—");
    expect(readout("RMSLE")).not.toBe("—");
  });
});

describe("метрики ранжирования", () => {
  it("не двигает Precision@K от перестановки внутри верхушки, а NDCG двигает", () => {
    render(<RankingBoard locale="ru" />);
    const precision = readout("Precision@K");
    const ndcg = readout("NDCG@K");

    const [, second] = screen.getAllByRole("button", { name: /^Поднять/ });
    fireEvent.click(second);

    expect(readout("Precision@K")).toBe(precision);
    expect(readout("NDCG@K")).not.toBe(ndcg);
  });

  it("даёт идеальному порядку NDCG, равную единице", () => {
    render(<RankingBoard locale="ru" />);
    fireEvent.click(screen.getByText("Идеальная"));
    expect(readout("NDCG@K")).toBe("1.000");
    // А Precision@5 при этом не единица: релевантных больше, чем мест.
    expect(readout("Precision@K")).toBe("100.0%");
  });

  it("наказывает за то, что нужное ушло вниз, только позиционные метрики", () => {
    render(<RankingBoard locale="ru" />);
    fireEvent.click(screen.getByText("Нужное внизу"));
    slide("Глубина выдачи", 8);
    // При K = 8 полнота полная, а NDCG и RR — нет.
    expect(readout("Recall@K")).toBe("100.0%");
    expect(Number(readout("NDCG@K"))).toBeLessThan(0.9);
    expect(Number(readout("RR (вклад в MRR)"))).toBeLessThan(0.3);
  });

  it("гасит всё, что ниже порога K", () => {
    render(<RankingBoard locale="ru" />);
    slide("Глубина выдачи", 3);
    const rows = screen.getAllByRole("listitem");
    expect(rows[2].hasAttribute("data-cut")).toBe(false);
    expect(rows[3].hasAttribute("data-cut")).toBe(true);
  });
});
