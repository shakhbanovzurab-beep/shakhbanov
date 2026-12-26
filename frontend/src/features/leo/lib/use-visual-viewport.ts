import { useEffect, type RefObject } from "react";

/**
 * Высота и сдвиг видимой части окна — в CSS-переменные элемента.
 *
 * На телефоне панель Leo занимает весь экран, и её высоту нельзя взять из
 * `100dvh`: экранная клавиатура в Safari и в Chrome по умолчанию не сжимает
 * окно, а наезжает на него, и поле ввода оказывалось бы под клавиатурой.
 * `visualViewport` знает, сколько экрана осталось на самом деле, а `offsetTop`
 * — насколько Safari сдвинул страницу, подтягивая поле к курсору.
 *
 * Переменные пишутся в стиль элемента, а не в состояние React: клавиатура
 * выезжает анимацией, и событий за это время десятки — перерисовывать ради них
 * всю переписку незачем. Читает переменные только мобильное правило в
 * `globals.css`; на широком экране они лежат без дела.
 */
export function useVisualViewport(ref: RefObject<HTMLElement | null>): void {
  useEffect(() => {
    const viewport = window.visualViewport;
    const element = ref.current;
    if (!viewport || !element) return;

    const sync = () => {
      element.style.setProperty("--leo-vh", `${viewport.height}px`);
      element.style.setProperty("--leo-vt", `${viewport.offsetTop}px`);
    };

    sync();
    viewport.addEventListener("resize", sync, { passive: true });
    viewport.addEventListener("scroll", sync, { passive: true });
    return () => {
      viewport.removeEventListener("resize", sync);
      viewport.removeEventListener("scroll", sync);
    };
  }, [ref]);
}
