"use client";

import { useEffect } from "react";

/**
 * Пояснения к частям формулы.
 *
 * Автор помечает кусок TeX как `\htmlData{note=…}`, разбор формулы отдаёт его
 * элементом с `data-note` и `tabindex`, а показывает пояснение этот файл.
 *
 * Плашка одна на страницу и позиционируется фиксированно. Сначала она была
 * сделана на чистом CSS — `content: attr(data-note)` у псевдоэлемента, — и
 * это не сработало дважды. Выносная формула лежит в прокручиваемом блоке:
 * `overflow-x: auto` нужен широким выражениям и вынуждает вторую ось быть
 * `hidden`, поэтому всё, что всплывало над строкой, срезалось по краю блока.
 * Попытка привязать плашку не к символу, а к блоку разбилась о KaTeX: внутри
 * его разметки хватает собственных позиционированных элементов, и до нужного
 * предка отсчёт не доходил. Фиксированная позиция не зависит ни от обрезки,
 * ни от чужих контекстов позиционирования.
 *
 * Обработчик делегированный и ничего не рисует в React: тело статьи приходит
 * готовым HTML, помеченные части приезжают в нём же.
 */

/** Зазор между символом и плашкой. */
const GAP = 10;
/** Отступ от краёв окна: плашка не должна упираться в них вплотную. */
const EDGE = 16;

let panel: HTMLElement | null = null;

/** Плашка заводится при первом показе: страницам без формул она не нужна. */
function ensurePanel(): HTMLElement {
  if (panel !== null) return panel;
  panel = document.createElement("div");
  panel.className = "math-note";
  panel.setAttribute("role", "tooltip");
  document.body.append(panel);
  return panel;
}

function show(target: Element): void {
  const note = target.getAttribute("data-note");
  if (note === null || note === "") return;

  const box = ensurePanel();
  box.textContent = note;
  box.dataset.shown = "true";

  // Размеры плашки известны только после того, как в неё легли слова.
  const rect = target.getBoundingClientRect();
  const size = box.getBoundingClientRect();

  // По горизонтали — по центру символа, но не за краями окна.
  const half = size.width / 2;
  const centre = rect.left + rect.width / 2;
  const left = Math.min(Math.max(centre - half, EDGE), window.innerWidth - size.width - EDGE);

  // По вертикали — над символом, а если сверху не помещается, под ним.
  const above = rect.top - size.height - GAP;
  const top = above < EDGE ? rect.bottom + GAP : above;

  box.style.left = `${Math.round(left)}px`;
  box.style.top = `${Math.round(top)}px`;
}

function hide(): void {
  if (panel !== null) delete panel.dataset.shown;
}

function onOver(event: Event): void {
  const target = event.target;
  if (!(target instanceof Element)) return;
  const note = target.closest("[data-note]");
  if (note === null) hide();
  else show(note);
}

function onOut(event: Event): void {
  const target = event.target;
  if (target instanceof Element && target.closest("[data-note]") !== null) hide();
}

/**
 * Прокрутка и смена размера окна прячут плашку, а не двигают её.
 *
 * Двигать значило бы считать положение на каждом кадре прокрутки ради
 * подсказки, которую читатель в этот момент уже не смотрит.
 */
function subscribe(): () => void {
  document.addEventListener("pointerover", onOver);
  document.addEventListener("pointerout", onOut);
  document.addEventListener("focusin", onOver);
  document.addEventListener("focusout", onOut);
  window.addEventListener("scroll", hide, { passive: true });
  window.addEventListener("resize", hide, { passive: true });

  return () => {
    document.removeEventListener("pointerover", onOver);
    document.removeEventListener("pointerout", onOut);
    document.removeEventListener("focusin", onOver);
    document.removeEventListener("focusout", onOut);
    window.removeEventListener("scroll", hide);
    window.removeEventListener("resize", hide);
    panel?.remove();
    panel = null;
  };
}

export function MathNotes() {
  useEffect(subscribe, []);
  return null;
}
