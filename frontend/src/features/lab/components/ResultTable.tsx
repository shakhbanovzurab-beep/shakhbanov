"use client";

import { keyed } from "@/features/leo/lib/keyed";

import { fill, type LabLabels } from "../lib/labels";
import type { CellValue, TableOutput } from "../types";

/**
 * Таблица результата: выдача SQL, датафрейм Spark, любой табличный вывод.
 *
 * Окно фиксированное, а не по содержимому: результат на пятьсот строк и два
 * десятка колонок иначе растягивает страницу так, что до кнопки «Выполнить»
 * приходится возвращаться прокруткой через весь экран. Тридцать строк и пять
 * колонок — то, что помещается перед глазами; остальное доезжает прокруткой
 * внутри самой таблицы, как в любом инструменте работы с данными.
 *
 * Шапка и колонка номеров прилипают к своим краям. Без этого горизонтальная
 * прокрутка широкой таблицы теряет и названия колонок, и номер строки — то
 * есть ровно то, по чему читатель понимает, на что смотрит.
 */

/** Строк в окне до прокрутки. */
const ROWS_IN_VIEW = 30;

/** Колонок в окне до прокрутки. */
const COLUMNS_IN_VIEW = 5;

/**
 * Высота строки и шапки в `rem`.
 *
 * Заданы числом, а не измеряются: окно должно быть ровно тридцать строк, и
 * высчитывать его по факту значило бы получить прыжок раскладки на первом же
 * длинном значении.
 */
const ROW_HEIGHT = 1.9;
const HEAD_HEIGHT = 2.4;

/** Числа выравниваются вправо: так столбец читается как столбец. */
function alignOf(value: CellValue): string {
  return typeof value === "number" ? "text-right tabular-nums" : "text-left";
}

function Cell({ value }: { value: CellValue }) {
  if (value === null) {
    return <span className="opacity-40 italic">NULL</span>;
  }
  if (typeof value === "boolean") {
    return <span>{value ? "true" : "false"}</span>;
  }
  return <span>{String(value)}</span>;
}

export function ResultTable({ output, labels }: { output: TableOutput; labels: LabLabels }) {
  if (output.rows.length === 0) {
    return <p className="lab-out px-4 py-6 text-center opacity-60">{labels.emptyRows}</p>;
  }

  const scrolls = output.rows.length > ROWS_IN_VIEW;
  const wide = output.columns.length > COLUMNS_IN_VIEW;

  /**
   * Ширина таблицы при широком результате.
   *
   * Ровно столько, чтобы в окно попало пять колонок: остальные уезжают за
   * край и доезжают прокруткой. При пяти и менее таблица занимает ширину
   * окна и не прокручивается вовсе.
   */
  const width = wide ? `${(output.columns.length / COLUMNS_IN_VIEW) * 100}%` : "100%";

  return (
    <div className="flex min-h-0 flex-col">
      <div
        className="overflow-auto overscroll-contain"
        style={{
          maxHeight: scrolls
            ? `calc(${HEAD_HEIGHT}rem + ${ROWS_IN_VIEW * ROW_HEIGHT}rem)`
            : undefined,
        }}
      >
        <table className="lab-out border-collapse" style={{ width, minWidth: "100%" }}>
          <thead>
            <tr>
              {/* Колонка номеров: помогает не потерять строку глазами и
                  сослаться на неё в вопросе к Leo. Прилипает к левому краю —
                  иначе при горизонтальной прокрутке номер уезжает первым.
                  Поля у неё вдвое уже, чем у колонок с данными, и ширина
                  сжата до содержимого: номер — это подпись к строке, а не
                  ещё одна колонка результата, и забирать под неё место
                  наравне с данными незачем. */}
              <th
                scope="col"
                className="sticky top-0 left-0 z-20 w-px border-r border-b border-[var(--color-divider)] bg-[var(--color-surface)] px-1.5 py-2 text-right font-normal opacity-45"
              >
                #
              </th>
              {output.columns.map((column) => (
                <th
                  key={column.name}
                  scope="col"
                  className="sticky top-0 z-10 border-b border-[var(--color-divider)] bg-[var(--color-surface)] px-3 py-2 text-left font-bold whitespace-nowrap"
                >
                  {column.name}
                  {column.type === null ? null : (
                    <span className="ml-1.5 font-normal opacity-50">{column.type}</span>
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {/* Ключ строки — её содержимое: у результата запроса нет
                идентификаторов, а позиция ключом быть не может — после
                другого ORDER BY React сопоставил бы по ней разные строки. */}
            {keyed(output.rows, (row) => row.map((value) => String(value)).join("")).map(
              ({ key, item }, index) => (
                <tr key={key} className="group even:bg-[var(--color-surface)]/45">
                  <td className="sticky left-0 z-10 w-px border-r border-[var(--color-divider)] bg-[var(--color-bg)] px-1.5 py-1.5 text-right align-top opacity-40 tabular-nums group-even:bg-[var(--color-surface)]">
                    {index + 1}
                  </td>
                  {item.map((value, cell) => (
                    <td
                      key={output.columns[cell]?.name ?? `c${cell}`}
                      className={`px-3 py-1.5 align-top whitespace-nowrap ${alignOf(value)}`}
                    >
                      <Cell value={value} />
                    </td>
                  ))}
                </tr>
              ),
            )}
          </tbody>
        </table>
      </div>

      <div className="flex items-center gap-3 border-t border-[var(--color-divider)] px-3 py-2 text-[12px] opacity-65">
        <span>
          {output.truncated
            ? fill(labels.shownOf, { n: output.rows.length, total: output.total_rows })
            : `${output.total_rows} ${labels.rows}`}
        </span>
        {output.note === null ? null : <span className="truncate">{output.note}</span>}
      </div>
    </div>
  );
}
