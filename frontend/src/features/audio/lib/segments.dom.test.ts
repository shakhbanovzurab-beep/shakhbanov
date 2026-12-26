import { beforeEach, describe, expect, it } from "vitest";

import {
  indexSegments,
  moveHighlight,
  segmentInView,
  segmentOfEvent,
} from "./segments";

/**
 * Пометки предложений в разметке статьи.
 *
 * Главное свойство — одна фраза бывает помечена несколькими элементами:
 * «Он писал <em>много</em> и быстро.» — это три текстовых узла с одним
 * номером. Указатель, знающий только про первый из них, подсвечивал бы фразу
 * кусками.
 */

const MARKUP = `
<article class="art-body">
  <p><span data-s="0">Первая фраза. </span><span data-s="1">Вторая с </span><em><span data-s="1">выделением</span></em><span data-s="1"> внутри.</span></p>
  <p><span data-s="2">Третья со <a href="/куда-то"><span data-s="2">ссылкой</span></a> внутри.</span></p>
</article>`;

beforeEach(() => {
  document.body.innerHTML = MARKUP;
});

describe("indexSegments", () => {
  it("собирает все элементы каждой фразы", () => {
    const index = indexSegments(document.body);
    expect(index.ordered).toEqual([0, 1, 2]);
    expect(index.byOrdinal.get(0)).toHaveLength(1);
    expect(index.byOrdinal.get(1)).toHaveLength(3);
  });

  it("возвращает пустой указатель без корня", () => {
    expect(indexSegments(null).ordered).toEqual([]);
  });
});

describe("moveHighlight", () => {
  it("подсвечивает фразу целиком, а не первый её кусок", () => {
    const index = indexSegments(document.body);
    moveHighlight(index, null, 1);
    expect(document.querySelectorAll(".aud-now")).toHaveLength(3);
  });

  it("снимает подсветку с прежней фразы", () => {
    const index = indexSegments(document.body);
    moveHighlight(index, null, 1);
    moveHighlight(index, 1, 0);
    expect(document.querySelectorAll(".aud-now")).toHaveLength(1);
    expect(index.byOrdinal.get(0)?.[0].classList.contains("aud-now")).toBe(true);
  });

  it("снимает подсветку совсем при выходе", () => {
    const index = indexSegments(document.body);
    moveHighlight(index, null, 2);
    moveHighlight(index, 2, null);
    expect(document.querySelectorAll(".aud-now")).toHaveLength(0);
  });
});

describe("segmentOfEvent", () => {
  it("находит фразу по щелчку внутри её пометки", () => {
    const mark = document.querySelector('[data-s="1"]');
    expect(segmentOfEvent(mark)).toBe(1);
  });

  it("находит фразу по щелчку во вложенном выделении", () => {
    const inner = document.querySelector("em [data-s]");
    expect(segmentOfEvent(inner)).toBe(1);
  });

  it("оставляет ссылку ссылкой", () => {
    // Щелчок по сноске обязан вести по сноске, а не перематывать озвучку.
    const inside = document.querySelector("a [data-s]");
    expect(segmentOfEvent(inside)).toBeNull();
  });

  it("молчит на щелчке мимо текста", () => {
    expect(segmentOfEvent(document.querySelector("article"))).toBeNull();
    expect(segmentOfEvent(null)).toBeNull();
  });
});

describe("segmentInView", () => {
  it("не падает на разметке без размеров", () => {
    // В jsdom вёрстки нет и все прямоугольники нулевые: проверяется, что
    // поиск возвращает осмысленный номер, а не выходит за границы списка.
    const index = indexSegments(document.body);
    expect(index.ordered).toContain(segmentInView(index));
  });

  it("отдаёт первую фразу на пустом указателе", () => {
    expect(segmentInView(indexSegments(null))).toBe(0);
  });
});
