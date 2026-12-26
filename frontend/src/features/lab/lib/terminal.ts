/**
 * Свёртка потока вывода в то, что видно на экране.
 *
 * Печать — это не текст, а последовательность действий над экраном. `tqdm`,
 * любой самодельный индикатор и обычный `print(..., end="\r")` рисуют полосу
 * тем, что возвращают каретку в начало строки и пишут поверх. Показать такой
 * поток как есть — значит вывалить читателю сотню строк вместо одной
 * растущей: ровно это и происходило.
 *
 * Здесь поток сворачивается в экран: возврат каретки ставит курсор в начало
 * строки, перевод строки уводит на следующую, управляющие
 * последовательности стирают и двигают. Получается то же, что показывает
 * Colab и обычный терминал, — одна строка, которая обновляется.
 *
 * Полноценного эмулятора терминала здесь нет и не нужно. Обрабатывается то,
 * чем пользуются индикаторы прогресса; раскраска и прочее отбрасывается —
 * учебному выводу цвета не нужны, а показывать вместо них `[32m` нельзя.
 */

/** Управляющая последовательность CSI: `ESC [ параметры буква`. */
const CSI = /^\[([0-9;]*)([A-Za-z])/;

/** Сколько строк экрана держать. Дальше — обрезка снизу, как в терминале. */
const MAX_LINES = 2000;

/**
 * Сворачивает поток в экранные строки.
 *
 * Возвращает массив строк, а не готовый текст: панель вывода сама решает,
 * как их рисовать, и обрезка длинного вывода считается по строкам.
 */
export function foldTerminal(stream: string): string[] {
  const lines: string[] = [""];
  let row = 0;
  let column = 0;

  const put = (text: string) => {
    const line = lines[row] ?? "";
    // Запись поверх, а не вставка: в этом вся суть возврата каретки.
    const padded = line.length < column ? line.padEnd(column, " ") : line;
    lines[row] = padded.slice(0, column) + text + padded.slice(column + text.length);
    column += text.length;
  };

  const down = (count: number) => {
    row += count;
    while (lines.length <= row) lines.push("");
  };

  for (let index = 0; index < stream.length; index += 1) {
    const char = stream[index];

    if (char === "\n") {
      down(1);
      column = 0;
      continue;
    }
    if (char === "\r") {
      column = 0;
      continue;
    }
    if (char === "\b") {
      column = Math.max(column - 1, 0);
      continue;
    }
    if (char === "\t") {
      // Табуляция до ближайшей позиции, кратной восьми, — как в терминале.
      put(" ".repeat(8 - (column % 8)));
      continue;
    }
    if (char === "") {
      const control = CSI.exec(stream.slice(index));
      if (control === null) {
        // Не распознанная последовательность: пропускаем сам ESC, чтобы он
        // не попал в текст непечатаемым символом.
        continue;
      }
      const [whole, rawParams, letter] = control;
      const amount = Number.parseInt(rawParams.split(";")[0] || "1", 10) || 1;
      index += whole.length - 1;

      if (letter === "A") row = Math.max(row - amount, 0);
      else if (letter === "B") down(amount);
      else if (letter === "C") column += amount;
      else if (letter === "D") column = Math.max(column - amount, 0);
      else if (letter === "G") column = Math.max(amount - 1, 0);
      else if (letter === "K") {
        const mode = Number.parseInt(rawParams || "0", 10);
        const line = lines[row] ?? "";
        if (mode === 0) lines[row] = line.slice(0, column);
        else if (mode === 1) lines[row] = " ".repeat(column) + line.slice(column);
        else lines[row] = "";
      } else if (letter === "J" && Number.parseInt(rawParams || "0", 10) === 2) {
        lines.length = 0;
        lines.push("");
        row = 0;
        column = 0;
      }
      // Всё остальное — раскраска и прочее оформление — отбрасывается.
      continue;
    }

    put(char);
  }

  // Хвостовая пустая строка — след последнего перевода строки, а не строка.
  if (lines.length > 1 && lines[lines.length - 1] === "") lines.pop();
  return lines.length > MAX_LINES ? lines.slice(lines.length - MAX_LINES) : lines;
}

/** Есть ли в потоке что-то, что требует свёртки. Проверка дешевле свёртки. */
export function needsFolding(stream: string): boolean {
  return stream.includes("\r") || stream.includes("") || stream.includes("\b");
}
