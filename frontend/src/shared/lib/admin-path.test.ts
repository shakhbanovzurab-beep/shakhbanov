import { afterEach, describe, expect, it, vi } from "vitest";

import { INTERNAL_ADMIN, adminPath, isAdminHidden } from "./admin-path";

/**
 * Один разбор на прокси и на layout админки: пока их было два, значение
 * `ADMIN_PATH` понималось по-разному и панель оказывалась недоступна.
 */
describe("adminPath", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it.each([
    ["/secret-desk", "/secret-desk"],
    ["secret-desk", "/secret-desk"],
    ["/secret-desk/", "/secret-desk"],
    ["  /secret-desk  ", "/secret-desk"],
  ])("приводит %j к %j", (raw, expected) => {
    vi.stubEnv("ADMIN_PATH", raw);
    expect(adminPath()).toBe(expected);
    expect(isAdminHidden()).toBe(true);
  });

  it.each(["", "   ", "/"])("считает %j отсутствующей настройкой", (raw) => {
    vi.stubEnv("ADMIN_PATH", raw);
    expect(adminPath()).toBe(INTERNAL_ADMIN);
    expect(isAdminHidden()).toBe(false);
  });

  it("без переменной оставляет обычный адрес", () => {
    vi.stubEnv("ADMIN_PATH", undefined);
    expect(adminPath()).toBe(INTERNAL_ADMIN);
  });
});
