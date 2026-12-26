import { describe, expect, it } from "vitest";

import { kopecksOf, postSlugs, productPayload, blankProduct } from "@/features/payments/admin/product-draft";
import { fill, formatRub, formatSize } from "@/features/payments/lib/money";
import { fileFormat, summaryPoints } from "@/features/payments/lib/product-view";
import { isBankUrl } from "@/features/payments/lib/redirect";

/** Деньги в интерфейсе: копейки ↔ рубли без потерь и чужие адреса оплаты. */

describe("суммы", () => {
  it("копейки показываются рублями, дробь — только когда она есть", () => {
    expect(formatRub(49_000, "ru")).toBe("490");
    expect(formatRub(49_050, "ru")).toBe("490,50");
    expect(formatRub(150_000_00, "en")).toBe("150,000");
  });

  it("цена из поля становится копейками без ошибки плавающей точки", () => {
    expect(kopecksOf("490")).toBe(49_000);
    expect(kopecksOf("490,50")).toBe(49_050);
    expect(kopecksOf(" 1 290.99 ")).toBe(129_099);
    expect(kopecksOf("19.99")).toBe(1_999);
    for (const bad of ["", "0", "abc", "1,999", "-5"]) expect(kopecksOf(bad)).toBeNull();
  });

  it("размер файла и подстановка в строку словаря", () => {
    expect(formatSize(512, "ru")).toBe("512 Б");
    expect(formatSize(1536, "en")).toBe("1.5 KB");
    expect(formatSize(20 * 1024 * 1024, "ru")).toBe("20 МБ");
    expect(fill("Купить за {price} ₽", { price: "490" })).toBe("Купить за 490 ₽");
    expect(fill("{unknown}", {})).toBe("{unknown}");
  });

  it("статьи товара — адреса, а не ссылки целиком; пустой перевод — null", () => {
    expect(postSlugs("lineynaya-regressiya, /blog/ponyatie-vektora\nblog/x")).toEqual([
      "lineynaya-regressiya",
      "ponyatie-vektora",
      "x",
    ]);
    const payload = productPayload({ ...blankProduct(), slug: " code ", title_ru: "Код" }, 100);
    expect(payload).toMatchObject({ slug: "code", title_en: null, summary_en: null, price: 100 });
  });
});

describe("переход к оплате", () => {
  it("уводит только на страницу банка по https", () => {
    expect(isBankUrl("https://securepay.tinkoff.ru/new/abc")).toBe(true);
    expect(isBankUrl("https://pay.tbank.ru/new/abc")).toBe(true);
    expect(isBankUrl("https://pay.tbank-online.com/WlmBz1xT")).toBe(true);
    expect(isBankUrl("https://tbank-online.com.evil.example/")).toBe(false);
    expect(isBankUrl("http://pay.tbank.ru/new/abc")).toBe(false);
    expect(isBankUrl("https://tbank.ru.evil.example/new")).toBe(false);
    expect(isBankUrl("https://eviltbank.ru/")).toBe(false);
    expect(isBankUrl("javascript:alert(1)")).toBe(false);
  });
});

describe("карточка товара", () => {
  it("формат файла даёт метку архива или файла", () => {
    expect(fileFormat("rfm-kit.zip")).toEqual({ label: "ZIP", archive: true });
    expect(fileFormat("templates.xlsx")).toEqual({ label: "XLSX", archive: false });
    expect(fileFormat("README")).toBeNull();
    expect(fileFormat(null)).toBeNull();
  });

  it("каждая строка описания — пункт списка, маркеры снимаются", () => {
    expect(summaryPoints("- SQL-витрина\n\n• Модуль на pandas\nНоутбук")).toEqual([
      "SQL-витрина",
      "Модуль на pandas",
      "Ноутбук",
    ]);
    expect(summaryPoints("Одной строкой")).toEqual(["Одной строкой"]);
  });
});
