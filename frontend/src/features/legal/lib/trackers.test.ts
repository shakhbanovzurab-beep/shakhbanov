import { describe, expect, it } from "vitest";

import { activeCategories, trackerCategory, trackerConfig, trackerCsp } from "./trackers";

describe("trackerConfig", () => {
  it("пустое окружение — ни одного сервиса и та же политика содержимого", () => {
    const config = trackerConfig({});

    expect(config).toEqual({});
    // Собственная статистика есть всегда: о ней спрашивают и без счётчиков.
    expect(activeCategories(config)).toEqual(["analytics"]);
    expect(trackerCsp(config)).toEqual({
      script: "",
      style: "",
      connect: "",
      img: "",
      media: "",
      font: "",
      frame: "",
    });
  });

  it("ключ, не похожий на ключ, не включает сервис", () => {
    expect(trackerConfig({ METRIKA_COUNTER_ID: "93446030; script-src *" })).toEqual({});
    expect(trackerConfig({ METRIKA_COUNTER_ID: "  " })).toEqual({});
  });

  it("счётчик добавляет хосты Метрики и категорию «аналитика»", () => {
    const config = trackerConfig({ METRIKA_COUNTER_ID: "93446030" });

    expect(config).toEqual({ metrika: "93446030" });
    expect(activeCategories(config)).toEqual(["analytics"]);
    expect(trackerCsp(config).connect).toContain("https://mc.yandex.ru");
    expect(trackerCsp(config).frame).toBe("");
  });

  it("GTM — в «аналитике» и пускает только хосты Google Tag Manager и GA4", () => {
    const config = trackerConfig({ GTM_CONTAINER_ID: "GTM-P8DFKH4C" });
    const csp = trackerCsp(config);

    expect(config).toEqual({ gtm: "GTM-P8DFKH4C" });
    expect(trackerCategory("gtm")).toBe("analytics");
    expect(activeCategories(config)).toEqual(["analytics"]);
    expect(csp.script).toBe(" https://www.googletagmanager.com");
    expect(csp.connect).toContain("https://*.google-analytics.com");
    // Рекламных хостов Google нет: Ads и Signals выключены.
    expect(`${csp.connect}${csp.img}`).not.toContain("doubleclick");
  });

  it("РСЯ работает без вопроса о согласии, но с хостами в политике", () => {
    const config = trackerConfig({ RSYA_BLOCK_ID: "R-A-2669465-24" });
    const csp = trackerCsp(config);

    expect(config).toEqual({ rsya: "R-A-2669465-24" });
    expect(trackerCategory("rsya")).toBeNull();
    expect(activeCategories(config)).toEqual(["analytics"]);
    expect(csp.frame).toContain("https://*.yandexadexchange.net");
    expect(csp.style).toContain("https://yastatic.net");
  });

  it("хост, нужный двум сервисам, попадает в политику один раз", () => {
    const csp = trackerCsp(trackerConfig({ METRIKA_COUNTER_ID: "93446030", RSYA_BLOCK_ID: "R-A-1-1" }));

    expect(csp.script.split(" ").filter((source) => source === "https://yastatic.net")).toHaveLength(1);
  });
});
