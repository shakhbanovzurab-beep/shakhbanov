"use client";

import {
  useCallback,
  useDeferredValue,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  type KeyboardEvent,
  type Ref,
} from "react";

import { keyed } from "@/features/leo/lib/keyed";

import type { Completion, Suggestion } from "../../lib/complete";
import { highlight } from "../../lib/highlight";
import type { LabLanguage } from "../../types";

import { editWithKey } from "./edit-keys";
import { Suggestions } from "./Suggestions";
import { useSuggestions } from "./useSuggestions";

/**
 * Редактор кода.
 *
 * Под прозрачным `<textarea>` лежит подсвеченная копия того же текста. Так
 * редактор получает настоящую каретку, выделение, отмену, мобильную
 * клавиатуру и экранный доступ — всё то, что пришлось бы изобретать заново в
 * редакторе на `contenteditable`, — и не тянет в бандл ни Monaco, ни
 * CodeMirror ради десятка строк учебного кода в теле статьи.
 *
 * Высота считается по числу строк, а не задаётся: внутренней прокрутки у
 * редактора нет, и подсветка не может разъехаться с текстом при скролле.
 * Горизонтально прокручивается контейнер — сразу оба слоя.
 *
 * Меряет высоту подсвеченный слой, а поле ввода растянуто по нему. Спрашивать
 * о ней поле нельзя: свою высоту оно считает само, по числу строк в `rows`, и
 * считает по-разному — в Safari строка выходит выше, чем в подсветке, разница
 * копится, и под сотней строк вставленного кода набиралась пустая страница.
 *
 * Сама подсветка держит ровно столько строк, сколько их в коде: недостающие
 * дописываются пустыми, лишние отбрасываются. Высота выходит из настоящих
 * строк текста, а не из вычисленной величины, — считать её в `calc` значило бы
 * повторить кегль и межстрочный интервал вторым местом и снова довериться
 * тому, как их сложит движок.
 */

type CodeEditorProps = {
  value: string;
  language: LabLanguage;
  onChange: (value: string) => void;
  /** Ctrl/Cmd + Enter: выполнить и остаться здесь же. */
  onRun?: () => void;
  /**
   * Shift + Enter: выполнить и перейти дальше.
   *
   * Разделение взято из Jupyter и Colab, где это разные действия и пальцы
   * читателя уже знают разницу. Если поведение не задано, работает `onRun`.
   */
  onRunNext?: () => void;
  /** Alt + Enter: выполнить и вставить новую ячейку следом. */
  onRunInsert?: () => void;
  readOnly?: boolean;
  /**
   * Подсказка для текущего места каретки.
   *
   * Считает вызывающий, а не редактор: SQL знает про таблицы запроса и схему
   * набора, Python — про имена в ядре. Редактору остаётся показать список и
   * вставить выбранное, и от языка это не зависит.
   */
  complete?: (code: string, cursor: number) => Completion | null;
  /** Минимальная высота в строках, чтобы пустой редактор не был щелью. */
  minRows?: number;
  label: string;
  /**
   * Ссылка на поле ввода.
   *
   * Нужна ноутбуку: Shift + Enter выполняет ячейку и переводит фокус в
   * следующую, а искать её текстовое поле запросом по документу — значит
   * зависеть от разметки. В React 19 `ref` передаётся обычным пропом, и
   * `forwardRef` для этого больше не нужен.
   */
  ref?: Ref<HTMLTextAreaElement>;
};

export function CodeEditor({
  value,
  language,
  onChange,
  onRun,
  onRunNext,
  onRunInsert,
  readOnly = false,
  complete,
  minRows = 6,
  label,
  ref,
}: CodeEditorProps) {
  const area = useRef<HTMLTextAreaElement>(null);
  const id = useId();

  // Поле нужно и компоненту (возврат каретки после правки), и вызывающему
  // (перевод фокуса между ячейками), поэтому ссылка раздваивается здесь.
  const attach = useCallback(
    (node: HTMLTextAreaElement | null) => {
      area.current = node;
      if (typeof ref === "function") ref(node);
      else if (ref) ref.current = node;
    },
    [ref],
  );

  // Подсветка отстаёт от ввода на кадр: набор текста не ждёт разбора, а
  // раскраска догоняет. На учебных двадцати строках это незаметно, но на
  // длинной ячейке ноутбука именно это держит ввод плавным.
  const deferred = useDeferredValue(value);
  const tokens = useMemo(() => highlight(deferred, language), [deferred, language]);
  const lineCount = Math.max(value.split("\n").length, minRows);

  // Строки полотна: подсвеченные, дополненные пустыми до нужного числа.
  //
  // Число берётся из `value`, а не из подсветки: та отстаёт на кадр, и высота
  // прыгала бы при быстром наборе — а вместе с ней и каретка, потому что поле
  // ввода растянуто по полотну. Пустые строки нужны и пустому редактору: без
  // них он был бы щелью в одну строку.
  const lines = useMemo(() => {
    const padded = tokens.slice(0, lineCount);
    while (padded.length < lineCount) padded.push([]);
    return padded;
  }, [tokens, lineCount]);

  /**
   * Куда поставить каретку, когда новый текст доедет до поля.
   *
   * Через ссылку и слой раскладки, а не через `requestAnimationFrame`: кадр
   * приходит после отрисовки, и следующий набранный символ успевал влезть
   * раньше него. Быстрая печать после Enter из-за этого перемешивала буквы —
   * каретка отскакивала назад между нажатиями.
   */
  const caret = useRef<number | null>(null);

  useLayoutEffect(() => {
    if (caret.current === null) return;
    area.current?.setSelectionRange(caret.current, caret.current);
    caret.current = null;
  });

  /** Заменяет выделение и возвращает каретку туда, где её ждёт читатель. */
  const replace = useCallback(
    (from: number, to: number, insert: string, at: number) => {
      caret.current = at;
      onChange(value.slice(0, from) + insert + value.slice(to));
    },
    [onChange, value],
  );

  /** Вставляет подсказку вместо набранного слова. */
  const accept = useCallback(
    (item: Suggestion, hint: Completion) => {
      area.current?.focus();
      replace(hint.from, hint.to, item.label, hint.from + item.label.length);
    },
    [replace],
  );

  // Разбирается на части сразу: объект целиком таскал бы за собой ссылку на
  // мерку шрифта, а читать ссылки при отрисовке нельзя.
  const { hint, active, metrics, ruler, refresh, reopen, close, caretAt, handleKey } =
    useSuggestions(value, accept, complete, readOnly);

  const handleKeyDown = useCallback(
    (event: KeyboardEvent<HTMLTextAreaElement>) => {
      // Клавиши открытого списка перехватываются первыми: иначе Enter уйдёт
      // в перевод строки, а Tab — в отступ, и выбрать подсказку будет нечем.
      if (handleKey(event)) return;

      if (event.key === "Enter" && (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)) {
        event.preventDefault();
        if (event.shiftKey) (onRunNext ?? onRun)?.();
        else if (event.altKey) (onRunInsert ?? onRun)?.();
        else onRun?.();
        return;
      }

      editWithKey(event, value, readOnly, replace);
    },
    [handleKey, onRun, onRunInsert, onRunNext, readOnly, replace, value],
  );

  return (
    <div className="lab-editor">
      <div className="flex min-w-max">
        <div aria-hidden className="lab-gutter sticky left-0 z-10 flex-none">
          {Array.from({ length: lineCount }, (_, index) => (
            <div key={index + 1}>{index + 1}</div>
          ))}
        </div>

        <div className="relative grid flex-1">
          {/* Подсветка — только картинка: читают и озвучивают textarea. */}
          <pre aria-hidden className="lab-code">
            <code>
              {keyed(lines, (line) => line.map(([, part]) => part).join("")).map(
                ({ key, item }, index) => (
                  <span key={key}>
                    {keyed(item, ([cls, part]) => cls + part).map(
                      ({ key: token, item: [cls, part] }) =>
                        cls === "" ? part : (
                          <span key={token} className={cls}>
                            {part}
                          </span>
                        ),
                    )}
                    {index < lines.length - 1 ? "\n" : null}
                  </span>
                ),
              )}
            </code>
          </pre>

          <textarea
            ref={attach}
            id={id}
            aria-label={label}
            className="lab-input"
            value={value}
            rows={lineCount}
            readOnly={readOnly}
            spellCheck={false}
            autoCapitalize="off"
            autoCorrect="off"
            autoComplete="off"
            data-gramm="false"
            onChange={(event) => {
              // Набор символа снимает ручное закрытие: читатель продолжил
              // печатать — значит подсказка снова уместна.
              reopen();
              onChange(event.target.value);
              refresh(event.target.value, event.target.selectionStart);
            }}
            onKeyDown={handleKeyDown}
            onKeyUp={(event) => {
              // Перемещение каретки стрелками и мышью меняет место, а не
              // текст: подсказку надо пересчитать, но не открывать заново
              // после Escape.
              if (event.key.startsWith("Arrow") || event.key === "Home" || event.key === "End") {
                refresh(value, event.currentTarget.selectionStart);
              }
            }}
            onBlur={close}
            role="combobox"
            aria-expanded={hint !== null}
            aria-controls={`${id}-hints`}
            aria-autocomplete="list"
          />

          {/* Мерка шрифта: десять знаков, по которым считается ширина
              символа и высота строки. Невидима и не участвует в раскладке. */}
          <span
            ref={ruler}
            aria-hidden
            className="lab-code pointer-events-none invisible absolute top-0 left-0 whitespace-pre"
          >
            0000000000
          </span>

          {hint === null ? null : (
            <Suggestions
              items={hint.items}
              active={active}
              at={caretAt(hint.to)}
              metrics={metrics}
              onPick={(item) => accept(item, hint)}
              labelledBy={`${id}-hints`}
            />
          )}
        </div>
      </div>
    </div>
  );
}
