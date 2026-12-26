import { describe, expect, it } from "vitest";

import { readEventStream, readJsonEventStream } from "./sse";

/** Тело ответа из кусков ровно в том виде, в каком их отдал бы сервер. */
function stream(...chunks: (string | Uint8Array)[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(typeof chunk === "string" ? encoder.encode(chunk) : chunk);
      }
      controller.close();
    },
  });
}

async function collect<T>(source: AsyncIterable<T>): Promise<T[]> {
  const out: T[] = [];
  for await (const item of source) out.push(item);
  return out;
}

/**
 * Разбор потока событий.
 *
 * Каждый случай здесь — то, что прежний однострочный разбор ломал молча:
 * ответ приезжал обрезанным, а выглядело это как «модель не дописала».
 */
describe("readEventStream", () => {
  it("читает событие, разрезанное границей пакета", async () => {
    const events = await collect(readEventStream(stream('data: {"a":', '1}\n\n')));
    expect(events).toEqual([{ event: "", data: '{"a":1}' }]);
  });

  it("склеивает несколько строк data через перевод строки", async () => {
    const events = await collect(readEventStream(stream("data: одна\ndata: две\n\n")));
    expect(events).toEqual([{ event: "", data: "одна\nдве" }]);
  });

  it("отдаёт последнее событие без завершающей пустой строки", async () => {
    const events = await collect(readEventStream(stream("data: первое\n\ndata: второе\n")));
    expect(events.map((item) => item.data)).toEqual(["первое", "второе"]);
  });

  it("понимает перевод строки прокси", async () => {
    const events = await collect(readEventStream(stream("event: step\r\ndata: x\r\n\r\n")));
    expect(events).toEqual([{ event: "step", data: "x" }]);
  });

  it("пропускает комментарии-пульсы", async () => {
    const events = await collect(readEventStream(stream(": keep-alive\n\ndata: x\n\n")));
    expect(events).toEqual([{ event: "", data: "x" }]);
  });

  it("держит кириллицу, разрезанную по байту", async () => {
    const bytes = new TextEncoder().encode("data: привет\n\n");
    const events = await collect(
      readEventStream(stream(bytes.slice(0, 9), bytes.slice(9))),
    );
    expect(events[0].data).toBe("привет");
  });

  it("сохраняет пустое значение data", async () => {
    const events = await collect(readEventStream(stream("data:\n\n")));
    expect(events).toEqual([{ event: "", data: "" }]);
  });

  it("отменяет чтение, когда потребитель вышел досрочно", async () => {
    let cancelled = false;
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(new TextEncoder().encode("data: 1\n\ndata: 2\n\n"));
      },
      cancel() {
        cancelled = true;
      },
    });

    for await (const first of readEventStream(body)) {
      expect(first.data).toBe("1");
      break;
    }
    expect(cancelled).toBe(true);
  });
});

describe("readJsonEventStream", () => {
  it("разбирает полезную нагрузку", async () => {
    const events = await collect(
      readJsonEventStream<{ event: string }>(stream('data: {"event":"done"}\n\n')),
    );
    expect(events).toEqual([{ event: "done" }]);
  });

  it("пропускает битое событие, но дочитывает поток", async () => {
    const events = await collect(
      readJsonEventStream<{ n: number }>(stream("data: {нет\n\ndata: {\"n\":2}\n\n")),
    );
    expect(events).toEqual([{ n: 2 }]);
  });
});
