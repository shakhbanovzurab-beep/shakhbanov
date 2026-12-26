/** Подписи доски «обусловленность» на двух языках. */

export const TEXT = {
  ru: {
    corr: "Связь признаков между собой",
    ridge: "Гребень: штраф за длину коэффициентов (λ)",
    axisA: "β₁ — коэффициент при первом признаке",
    axisB: "β₂ — коэффициент при втором",
    figure: "Шестьдесят оценок коэффициентов в их собственных осях",
    truth: "истина: β₁ = β₂ = 1",
    keyDraw: "оценка по пересобранной выборке",
    keyTruth: "истинные коэффициенты",
    keySum: "прямая β₁ + β₂ = 2",
    condX: "Обусловленность X",
    condG: "Обусловленность XᵀX",
    squared: "ровно квадрат соседнего числа",
    spreadA: "Разброс β₁",
    spreadSum: "Разброс суммы β₁ + β₂",
    error: "Ошибка прогноза",
    hint: "Двигайте связь признаков и следите не за пятном целиком, а за двумя нижними числами: разбросом одного коэффициента и разбросом их суммы.",
    calm: "Признаки почти независимы, и оценки собираются плотным пятном вокруг истины. Обусловленность мала, каждый коэффициент определён своими данными.",
    stretched:
      "Пятно вытянулось в полосу вдоль прямой β₁ + β₂ = 2. Посмотрите на два нижних числа: разброс отдельного коэффициента вырос в разы, разброс их суммы — почти нет. Данные прекрасно знают, сколько добавить в сумме, и не знают, кому именно: признаки почти повторяют друг друга, и перекинуть вес с одного на другой почти ничего не стоит.",
    predicts:
      "И главное, чего обычно не говорят: ошибка прогноза при этом почти не выросла. Мультиколлинеарность — беда интерпретации, а не предсказания. Читать такие коэффициенты по отдельности («первый признак добавляет столько-то») нельзя; предсказывать ими можно.",
    ridged:
      "Гребень стягивает полосу обратно в пятно: штраф за длину вектора коэффициентов запрещает одному уезжать в плюс, а другому в минус. Платой служит смещение — оценки садятся ближе к нулю, чем истина. Это честная сделка: немного смещения в обмен на устойчивость.",
  },
  en: {
    corr: "How closely the features track each other",
    ridge: "Ridge: penalty on the length of the coefficients (λ)",
    axisA: "β₁ — coefficient of the first feature",
    axisB: "β₂ — coefficient of the second",
    figure: "Sixty coefficient estimates in their own axes",
    truth: "truth: β₁ = β₂ = 1",
    keyDraw: "estimate from a resampled set",
    keyTruth: "true coefficients",
    keySum: "the line β₁ + β₂ = 2",
    condX: "Condition number of X",
    condG: "Condition number of XᵀX",
    squared: "exactly the square of the number beside it",
    spreadA: "Spread of β₁",
    spreadSum: "Spread of β₁ + β₂",
    error: "Prediction error",
    hint: "Move the feature linkage and watch not the cloud as a whole but the two bottom numbers: the spread of one coefficient and the spread of their sum.",
    calm: "The features are nearly independent and the estimates gather in a tight cloud around the truth. The condition number is small, every coefficient is pinned down by its own data.",
    stretched:
      "The cloud has stretched into a band along the line β₁ + β₂ = 2. Look at the two bottom numbers: the spread of a single coefficient grew several times over, the spread of their sum barely at all. The data know perfectly well how much to add in total and do not know to whom: the features nearly repeat each other, and moving weight from one to the other costs almost nothing.",
    predicts:
      "And the main thing usually left unsaid: the prediction error has barely grown. Multicollinearity is a trouble of interpretation, not of prediction. Reading such coefficients one by one («the first feature adds so much») is not allowed; predicting with them is.",
    ridged:
      "The ridge pulls the band back into a cloud: the penalty on the length of the coefficient vector forbids one to run into the plus while the other runs into the minus. The price is bias — the estimates settle closer to zero than the truth. It is an honest trade: a little bias for stability.",
  },
} as const;
