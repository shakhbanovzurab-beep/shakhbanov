"use client";

import { useEffect } from "react";

import { ARTICLE_SELECTOR } from "../lib/segments";

/** Панель проигрывателя встаёт по колонке текста статьи. */
export function useColumnPlacement() {
  // --- Панель встаёт по колонке текста ---
  //
  // Меряется настоящий элемент статьи, а не повторяется в CSS сетка макета:
  // вторая правда о вёрстке разъехалась бы с первой на ближайшей правке
  // колонок. Значения кладутся в свойства корня, поэтому отрисовка React ни
  // при чём — перевёрстка окна не должна трогать дерево.
  useEffect(() => {
    const article = document.querySelector(ARTICLE_SELECTOR);
    if (article === null) return;

    const place = () => {
      const box = article.getBoundingClientRect();
      const root = document.documentElement.style;
      root.setProperty("--aud-left", `${Math.round(box.left)}px`);
      root.setProperty("--aud-width", `${Math.round(box.width)}px`);
    };
    place();

    const watcher = new ResizeObserver(place);
    watcher.observe(article);
    // Ширина колонки от прокрутки не зависит, а вот левый край — зависит от
    // ширины окна и от того, появилась ли полоса прокрутки.
    window.addEventListener("resize", place);
    return () => {
      watcher.disconnect();
      window.removeEventListener("resize", place);
      const root = document.documentElement.style;
      root.removeProperty("--aud-left");
      root.removeProperty("--aud-width");
    };
  }, []);
}
