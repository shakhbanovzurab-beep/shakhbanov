import { keyed } from "@/features/leo/lib/keyed";
import type { CodeToken } from "@/features/leo/types";

/**
 * Раскрашенный код.
 *
 * Классы — те же короткие имена Pygments, что и у кода в статьях, поэтому
 * подсветка берёт готовую палитру темы и одинаково выглядит в светлой и
 * тёмной. Токены без класса выводятся как есть — это пробелы и пунктуация.
 */
export function Highlighted({ tokens }: { tokens: CodeToken[][] }) {
  const lines = keyed(tokens, (line) => line.map(([, text]) => text).join(""));

  return lines.map(({ key, item }, index) => (
    <span key={key}>
      {keyed(item, ([cls, text]) => cls + text).map(({ key: id, item: [cls, text] }) =>
        cls ? (
          <span key={id} className={cls}>
            {text}
          </span>
        ) : (
          text
        ),
      )}
      {/* Перевод строки — часть содержимого <pre>, но не после последней:
          иначе внизу появится пустая строка, и колонка номеров разъедется. */}
      {index < lines.length - 1 ? "\n" : null}
    </span>
  ));
}
