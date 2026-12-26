import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const alias = { "@": fileURLToPath(new URL("./src", import.meta.url)) };

/**
 * Тесты фронтенда.
 *
 * Два набора в одном прогоне. Разбор потоков, адреса и карта переезда — это
 * узлы: гонять их в jsdom медленнее и, что важнее, там незаметно прошла бы
 * случайная зависимость серверного кода от браузерных объектов. Разметка
 * редактора и очистка HTML, наоборот, требуют настоящего DOM — их файлы
 * помечены `.dom.` и идут отдельным набором.
 */
export default defineConfig({
  test: {
    coverage: {
      provider: "v8",
      reporter: ["text-summary"],
      include: ["src/shared/lib/**", "src/features/comments/lib/**"],
    },
    projects: [
      {
        plugins: [react()],
        resolve: { alias },
        test: {
          name: "node",
          environment: "node",
          include: ["src/**/*.test.ts"],
          exclude: ["**/*.dom.test.ts"],
        },
      },
      {
        plugins: [react()],
        resolve: { alias },
        test: {
          name: "dom",
          environment: "jsdom",
          include: ["src/**/*.dom.test.ts", "src/**/*.test.tsx"],
        },
      },
    ],
  },
});
