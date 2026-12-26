"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type RefObject,
} from "react";
import { createPortal } from "react-dom";

import { BlockMenu } from "./BlockMenu";
import type { FormatLabels } from "./format-labels";
import { LinkField } from "./LinkField";
import { PillButton } from "./PillButton";

/** Зазор между выделением и пилюлей. */
const GAP = 12;
/** Высота пилюли: на неё она поднимается над строкой. */
const HEIGHT = 40;
/** Отступ от краёв окна, за которые пилюля не заходит. */
const EDGE = 10;

type Spot = { x: number; y: number; host: HTMLElement };

type FormatPillProps = {
  fieldRef: RefObject<HTMLDivElement | null>;
  /** Применяет команду редактирования к текущему выделению. */
  onCommand: (command: string, value?: string) => void;
  labels: FormatLabels;
};

/**
 * Панель форматирования над выделенным текстом.
 *
 * Постоянного тулбара у редактора нет намеренно: он занимает строку над полем
 * всегда, а нужен в те секунды, когда человек правит уже написанное. Пилюля
 * появляется по выделению и там же исчезает.
 *
 * Встаёт по центру над выделенным фрагментом. Координаты даёт сам браузер:
 * поле редактируемое, и у выделения внутри него есть настоящий Range.
 *
 * Рисуется порталом в body: у `.app` задан container-type, а он делает элемент
 * содержащим блоком для position:fixed — внутри статьи пилюля отсчитывала бы
 * координаты от `.app` и уезжала вниз на высоту шапки. Тем же приёмом
 * пользуется меню выделения в статье.
 */
export function FormatPill({ fieldRef, onCommand, labels }: FormatPillProps) {
  const [spot, setSpot] = useState<Spot | null>(null);
  // Адрес будущей ссылки; null — поля адреса нет и пилюля обычная.
  const [href, setHref] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  // Выделение на момент нажатия «Ссылка»: пока набирают адрес, курсор стоит
  // в поле ввода, и делать ссылку было бы не из чего.
  const target = useRef<Range | null>(null);
  const isLinking = useRef(false);

  useEffect(() => {
    const field = fieldRef.current;
    if (!field) return;

    const read = () => {
      // Пока набирают адрес, пилюля замирает: выделение ушло в поле ввода, и
      // обычная проверка сочла бы его чужим и убрала бы панель из-под рук.
      if (isLinking.current) return;
      const selection = field.ownerDocument.getSelection();
      // Выделение вне этого поля к нему отношения не имеет; схлопнутое —
      // это просто курсор, и форматировать в нём нечего.
      if (
        !selection ||
        selection.isCollapsed ||
        selection.rangeCount === 0 ||
        !field.contains(selection.anchorNode)
      ) {
        setSpot(null);
        return;
      }

      const box = selection.getRangeAt(0).getBoundingClientRect();
      if (!box.width && !box.height) return;

      // Края окна учитываются здесь, а не при рендере: серверному рендеру
      // читать window нечем, а этот обработчик живёт только в браузере.
      setSpot({
        x: Math.min(Math.max(box.left + box.width / 2, EDGE + HEIGHT), window.innerWidth - EDGE),
        y: Math.max(EDGE, box.top - HEIGHT - GAP),
        host: field.ownerDocument.body,
      });
    };

    document.addEventListener("selectionchange", read);
    return () => document.removeEventListener("selectionchange", read);
  }, [fieldRef]);

  // mousedown вместо click: click срабатывает после blur, а тот уже снял бы
  // выделение — форматировать было бы нечего.
  const hold = useCallback((event: React.MouseEvent) => event.preventDefault(), []);

  const isOpen = href !== null;
  useEffect(() => {
    if (isOpen) input.current?.focus();
  }, [isOpen]);

  const beginLink = () => {
    const selection = fieldRef.current?.ownerDocument.getSelection();
    if (selection && selection.rangeCount > 0) {
      target.current = selection.getRangeAt(0).cloneRange();
    }
    isLinking.current = true;
    setHref("https://");
  };

  const closeLink = () => {
    isLinking.current = false;
    setHref(null);
  };

  const applyLink = () => {
    const address = (href ?? "").trim();
    const saved = target.current;
    const field = fieldRef.current;
    closeLink();
    if (address === "" || address === "https://" || !saved || !field) return;
    // Выделение возвращается в поле перед командой: execCommand делает ссылку
    // из текущего выделения, а оно всё это время было в поле адреса.
    field.focus();
    const selection = field.ownerDocument.getSelection();
    selection?.removeAllRanges();
    selection?.addRange(saved);
    onCommand("link", address);
  };

  if (spot === null) return null;

  return createPortal(
    <div
      role="toolbar"
      aria-label={labels.format}
      onMouseDown={hold}
      style={{ left: spot.x, top: spot.y }}
      className="fixed z-[92] flex -translate-x-1/2 animate-[sel-pop_0.22s_cubic-bezier(.2,.7,.3,1)_both] items-center gap-0.5 rounded-full bg-[var(--color-text)] px-1.5 py-1 text-[var(--color-bg)] shadow-[var(--shadow-lg)]"
    >
      {isOpen ? (
        <LinkField
          inputRef={input}
          href={href ?? ""}
          labels={labels}
          onChange={setHref}
          onApply={applyLink}
          onCancel={closeLink}
        />
      ) : (
        <>
      <PillButton label={labels.bold} onPress={() => onCommand("bold")}>
        <span className="text-[15px] font-extrabold">B</span>
      </PillButton>
      <PillButton label={labels.italic} onPress={() => onCommand("italic")}>
        <span className="font-[Georgia,serif] text-[16px] italic">I</span>
      </PillButton>
      <PillButton label={labels.link} onPress={beginLink}>
        <svg
          aria-hidden
          width="15"
          height="15"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.9"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M10 13.5a4 4 0 0 0 5.7 0l2.8-2.8a4 4 0 1 0-5.7-5.7L11.6 6.2" />
          <path d="M14 10.5a4 4 0 0 0-5.7 0l-2.8 2.8a4 4 0 1 0 5.7 5.7l1.2-1.2" />
        </svg>
      </PillButton>
      <PillButton label={labels.formula} onPress={() => onCommand("formula")}>
        <span className="font-['Times_New_Roman',Georgia,serif] text-[17px] italic">∑</span>
      </PillButton>

      <span aria-hidden className="mx-1 h-4 w-px bg-current opacity-25" />

      <BlockMenu labels={labels} onPick={(tag) => onCommand("block", tag)} />
        </>
      )}
    </div>,
    spot.host,
  );
}
