import { describe, expect, it } from "vitest";

import { closeTarget } from "./close-target";

describe("закрытие окна входа", () => {
  it("возвращает на открытую страницу того же языка", () => {
    expect(closeTarget("/blog/x?ref=1#h", "ru")).toBe("/blog/x?ref=1#h");
    expect(closeTarget("/en/blog/what-is-a-vector", "en")).toBe("/en/blog/what-is-a-vector");
  });

  it("не возвращает в закрытый раздел, а уводит на главную языка", () => {
    expect(closeTarget("/account", "ru")).toBe("/");
    expect(closeTarget("/account?tab=security", "ru")).toBe("/");
    expect(closeTarget("/en/favorites", "en")).toBe("/en");
  });

  it("не путает закрытый раздел с похожим адресом", () => {
    expect(closeTarget("/accounting-basics", "ru")).toBe("/accounting-basics");
  });
});
