/**
 * Чтение потока событий (SSE) из тела ответа.
 *
 * Своё чтение вместо `EventSource` нужно потому, что и агент, и лаборатория
 * запускают поток методом POST с телом, а `EventSource` умеет только GET.
 *
 * Разбор был написан дважды — в провайдере Leo и в клиенте лаборатории — и оба
 * раза с одинаковыми упущениями:
 *
 *  - `/^data:\s*(.+)$/m` берёт **первую** строку `data:` в событии, тогда как
 *    стандарт разрешает их несколько и требует склеивать через перевод строки.
 *    Многострочный ответ приезжал обрезанным до первой строки;
 *  - остаток буфера после конца потока отбрасывался. Событие, за которым не
 *    успела прийти пустая строка — а именно так выглядит поток, оборванный на
 *    последнем токене, — пропадало целиком;
 *  - разделителем считался только `\n\n`, хотя прокси вправе отдать `\r\n\r\n`.
 *
 * Здесь разбор один на всех и по стандарту: событие заканчивается пустой
 * строкой, поля `data:` склеиваются, комментарии (`:` в начале строки —
 * ими держат соединение живым) игнорируются.
 */

/** Разделитель полей: двоеточие и один необязательный пробел после него. */
const FIELD = /^([^:]*):?[ ]?(.*)$/;

/** Одно событие потока в разобранном виде. */
export type ServerSentEvent = {
  /** Имя события; пустое, если поле `event:` не пришло. */
  event: string;
  /** Склеенное содержимое полей `data:`. */
  data: string;
};

/** Разбирает одно событие; `null`, если содержательных полей в нём нет. */
function parseFrame(frame: string): ServerSentEvent | null {
  let event = "";
  const data: string[] = [];

  for (const line of frame.split("\n")) {
    // Комментарий-пульс: приходит регулярно, чтобы прокси не закрыл соединение.
    if (line === "" || line.startsWith(":")) continue;
    const parsed = FIELD.exec(line);
    if (!parsed) continue;
    const [, field, value] = parsed;
    if (field === "data") data.push(value);
    else if (field === "event") event = value;
  }

  return data.length === 0 ? null : { event, data: data.join("\n") };
}

/**
 * События из тела ответа, по одному, до конца потока.
 *
 * Тело обязано быть; вызывающий проверяет `response.ok` сам, потому что
 * сообщение об ошибке у него своё.
 */
export async function* readEventStream(
  body: ReadableStream<Uint8Array>,
): AsyncIterable<ServerSentEvent> {
  const reader = body.getReader();
  // Декодируем сами, а не через `TextDecoderStream`: `{ stream: true }` держит
  // многобайтовый символ, разрезанный границей пакета, до прихода остатка.
  // Кириллица в ответе — два байта на букву, и попасть на такую границу легко.
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      // Прокси вправе переносить строки по-своему; приводим к одной форме.
      buffer += decoder.decode(value, { stream: true }).replaceAll("\r\n", "\n");

      const frames = buffer.split("\n\n");
      // Последний кусок либо пуст, либо это недочитанное событие.
      buffer = frames.pop() ?? "";
      for (const frame of frames) {
        const parsed = parseFrame(frame);
        if (parsed) yield parsed;
      }
    }

    // Поток кончился без завершающей пустой строки: событие всё равно полное.
    const tail = parseFrame(buffer + decoder.decode());
    if (tail) yield tail;
  } finally {
    // Отмена доходит до сети, а не только до цикла. Потребитель вправе выйти
    // из `for await` досрочно — по отмене или потому, что дождался нужного
    // события, — и тогда без явной отмены соединение осталось бы висеть, а
    // сервер продолжал бы считать ответ нужным. На дочитанном потоке отмена
    // ничего не делает, так что различать эти случаи незачем.
    await reader.cancel().catch(() => {});
  }
}

/**
 * События, разобранные из JSON.
 *
 * Событие с неразбираемым `data` пропускается, а не роняет поток: половина
 * ответа лучше, чем сообщение об ошибке вместо всего ответа.
 */
export async function* readJsonEventStream<T>(
  body: ReadableStream<Uint8Array>,
): AsyncIterable<T> {
  for await (const message of readEventStream(body)) {
    let payload: T;
    try {
      payload = JSON.parse(message.data) as T;
    } catch {
      continue;
    }
    yield payload;
  }
}
