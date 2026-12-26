/** Подписи доски «виды линейной модели» на двух языках. */

export const TEXT = {
  ru: {
    balconyMixed: "−1.50 + 0.035·площадь",
    kind: "Модель",
    binary: "Бинарный признак",
    continuous: "Непрерывный признак",
    multi: "Множественная",
    interaction: "Со взаимодействием",
    figure: "Сорок квартир: цена против площади, с балконом и без",
    keyNo: "без балкона",
    keyYes: "с балконом",
    formula: "Уравнение",
    balcony: "Вклад балкона",
    area: "Вклад метра",
    reads: "Читается как",
    hint: "Переключайте модель и следите за строкой «вклад балкона».",
    fBinary: "цена = 8.50 + 2.10 · балкон",
    fCont: "цена = 2.80 + 0.185 · площадь",
    fMulti: "цена = 2.50 + 0.175 · площадь + 0.85 · балкон",
    fInter: "цена = 3.20 + 0.160 · площадь − 1.50 · балкон + 0.035 · площадь · балкон",
    rBinary: "разница средних цен между группами",
    rCont: "прибавка к цене за квадратный метр",
    rMulti: "разница между группами при одинаковой площади",
    rInter: "сам по себе — ничего",
    vBinary:
      "Площади в модели нет вовсе: две горизонтали — это просто средние цены двух групп. Свободный член 8.50 — средняя цена без балкона, коэффициент 2.10 — насколько дороже с балконом. Пока всё честно, но вопрос, на который это отвечает, — «на сколько отличаются группы», а не «сколько стоит балкон».",
    vCont:
      "Теперь наоборот: балкона в модели нет, есть одна прямая на всех. Коэффициент 0.185 — прибавка за квадратный метр. Свободный член 2.80 — цена квартиры нулевой площади, то есть число без смысла: нулевых квартир в данных нет, и держится оно там только затем, чтобы прямая встала на нужную высоту.",
    vMulti:
      "Оба признака сразу — и коэффициент балкона упал с 2.10 до 0.85. Ничего не сломалось: просто раньше он вбирал в себя и то, что квартиры с балконом крупнее. Теперь площадь взяла эту часть на себя, и 0.85 означает уже другое — разницу между группами ПРИ ОДИНАКОВОЙ ПЛОЩАДИ. На графике это две параллельные прямые: уровни разные, наклон один.",
    vInter:
      "Прямые перестали быть параллельными. Взаимодействие разрешает наклонам различаться: без балкона метр стоит 0.160, с балконом — 0.195. А главный эффект балкона, −1.50, читать по отдельности больше нельзя вовсе: он означает разницу при нулевой площади, которой не бывает. Читать надо всю пару сразу — или центрировать площадь, и тогда он снова станет разницей для среднего объекта.",
  },
  en: {
    balconyMixed: "−1.50 + 0.035·area",
    kind: "Model",
    binary: "Binary feature",
    continuous: "Continuous feature",
    multi: "Multiple",
    interaction: "With interaction",
    figure: "Forty flats: price against area, with and without a balcony",
    keyNo: "no balcony",
    keyYes: "with balcony",
    formula: "Equation",
    balcony: "Contribution of the balcony",
    area: "Contribution of a square metre",
    reads: "Reads as",
    hint: "Switch the model and watch the «contribution of the balcony» row.",
    fBinary: "price = 8.50 + 2.10 · balcony",
    fCont: "price = 2.80 + 0.185 · area",
    fMulti: "price = 2.50 + 0.175 · area + 0.85 · balcony",
    fInter: "price = 3.20 + 0.160 · area − 1.50 · balcony + 0.035 · area · balcony",
    rBinary: "the difference of group means",
    rCont: "the addition per square metre",
    rMulti: "the difference between groups at equal area",
    rInter: "on its own — nothing",
    vBinary:
      "Area is not in the model at all: the two horizontals are simply the mean prices of the two groups. The intercept 8.50 is the mean price without a balcony, the coefficient 2.10 is how much dearer with one. So far so honest, but the question this answers is «how far apart are the groups», not «what does a balcony cost».",
    vCont:
      "Now the other way round: no balcony in the model, one line for everyone. The coefficient 0.185 is the addition per square metre. The intercept 2.80 is the price of a flat of zero area, a number without meaning: there are no zero flats in the data, and it stays there only to put the line at the right height.",
    vMulti:
      "Both features at once — and the balcony coefficient fell from 2.10 to 0.85. Nothing broke: it simply used to absorb the fact that flats with balconies are larger. Area has now taken that part over, and 0.85 means something else — the difference between groups AT EQUAL AREA. On the chart that is two parallel lines: different levels, one slope.",
    vInter:
      "The lines are no longer parallel. An interaction lets the slopes differ: without a balcony a metre costs 0.160, with one 0.195. And the main effect of the balcony, −1.50, can no longer be read on its own at all: it means the difference at zero area, which does not exist. The pair has to be read together — or area centred, and then it becomes the difference for an average object again.",
  },
} as const;
