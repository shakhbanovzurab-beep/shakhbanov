"use client";

import { useEffect } from "react";

import { saveFolded } from "@/features/posts/lib/code-fold";

/** Имя анимации подсказки «Скопировано»: по её концу снимается отметка. */
const FEEDBACK_ANIMATION = "codeblk-copied";

/**
 * Копирование и сворачивание блоков кода в статье.
 *
 * Тело статьи приходит готовым HTML с бэкенда, поэтому обработчик вешается
 * делегированно на документ, а не на разметку: обернуть .art-body в свой
 * контейнер нельзя — стили опираются на прямых потомков (`> p:first-child`).
 * Компонент ничего не рисует, вся разметка кнопки уже в HTML статьи.
 *
 * Текст собирается из построчных .cl, а не из textContent всего блока: между
 * строками намеренно нет переводов строки, иначе интерлиньяж удваивается.
 *
 * Свёрнутое состояние живёт атрибутом на <figure>: разметка приходит с сервера
 * готовой строкой, и держать её состояние в React нечем. Оно же уходит в
 * localStorage, а возвращает его до отрисовки CodeFoldScript.
 *
 * Подтверждение снимается по концу CSS-анимации, а не по таймеру: так оно
 * переживает повторные нажатия и не оставляет висящих setTimeout.
 */
export function CodeCopyHandler() {
  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      const target = event.target;
      if (!(target instanceof Element)) return;

      const fold = target.closest<HTMLButtonElement>("button.codeblk-fold");
      if (fold) {
        const figure = fold.closest<HTMLElement>(".codeblk-fig");
        if (!figure) return;
        const collapsed = figure.dataset.collapsed !== undefined;
        if (collapsed) delete figure.dataset.collapsed;
        else figure.dataset.collapsed = "true";
        fold.setAttribute("aria-expanded", String(collapsed));
        const label = (collapsed ? fold.dataset.foldLabel : fold.dataset.unfoldLabel) ?? "";
        fold.setAttribute("aria-label", label);
        fold.setAttribute("title", label);

        // Номера блоков в порядке следования — их же читает CodeFoldScript.
        const figures = [...document.querySelectorAll(".codeblk-fig")];
        const folded = figures.flatMap((node, index) =>
          node instanceof HTMLElement && node.dataset.collapsed !== undefined ? [index] : [],
        );
        saveFolded(location.pathname, folded);
        return;
      }

      const button = target.closest<HTMLButtonElement>("button.codeblk-copy");
      if (!button) return;

      const lines = button.closest(".codeblk-fig")?.querySelectorAll(".cl");
      if (!lines || lines.length === 0) return;

      const code = [...lines].map((line) => line.textContent ?? "").join("\n");
      void navigator.clipboard?.writeText(code).then(() => {
        delete button.dataset.copied;
        // Перезапуск анимации: без перерисовки повторное нажатие её не начнёт.
        void button.offsetWidth;
        button.dataset.copied = "true";
        // Галочку не видно скринридеру — подтверждение уходит в подпись.
        button.setAttribute("aria-label", button.dataset.copiedLabel ?? "");
      });
    };

    const onAnimationEnd = (event: AnimationEvent) => {
      if (event.animationName !== FEEDBACK_ANIMATION) return;
      const target = event.target;
      if (!(target instanceof Element)) return;

      // Анимация идёт на иконке, поэтому отметку снимаем с её кнопки.
      const button = target.closest<HTMLButtonElement>("button.codeblk-copy");
      if (!button) return;
      delete button.dataset.copied;
      button.setAttribute("aria-label", button.dataset.copyLabel ?? "");
    };

    document.addEventListener("click", onClick);
    document.addEventListener("animationend", onAnimationEnd);
    return () => {
      document.removeEventListener("click", onClick);
      document.removeEventListener("animationend", onAnimationEnd);
    };
  }, []);

  return null;
}
