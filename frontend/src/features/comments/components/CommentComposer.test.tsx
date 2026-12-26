import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CommentComposer, type ComposerLabels } from "./CommentComposer";

/**
 * Редактор комментария как его видит читатель: характеризационный набор.
 *
 * Снимки фиксируют разметку, вложения, отказы и ушедшие запросы до разреза
 * компонента. Подписи — имена своих ключей: так снимок показывает, какая
 * подпись где стоит, и не зависит от словаря.
 */

const labels = new Proxy({} as ComposerLabels, { get: (_, key) => `«${String(key)}»` });
const VIEWER = { name: "Анна", avatarUrl: null };

type Reply = { status: number; body?: unknown };
type Call = { path: string; body: unknown };

/** Подменяет `fetch`: ответы по пути выдаются по очереди, последний повторяется. */
function stubFetch(replies: Record<string, Reply[]>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", (input: string, init?: RequestInit) => {
    const path = String(input);
    const raw = init?.body;
    const body = raw instanceof FormData ? [...raw.keys()] : JSON.parse(String(raw ?? "null"));
    calls.push({ path, body });
    const queue = replies[path] ?? [{ status: 500 }];
    const reply = queue.length > 1 ? (queue.shift() as Reply) : queue[0];
    return Promise.resolve(Response.json(reply.body ?? {}, { status: reply.status }));
  });
  return calls;
}

function files(...names: string[]) {
  return names.map((name) => new File(["x".repeat(2048)], name, { type: "image/png" }));
}

function upload(container: HTMLElement, list: File[]) {
  fireEvent.change(container.querySelector("input[type=file]") as HTMLInputElement, {
    target: { files: list },
  });
}

/** Чип появляется раньше, чем гаснет загрузка: снимок — после неё. */
async function idle(container: HTMLElement) {
  await waitFor(() =>
    expect(container.querySelector("button[type=submit]")).toHaveProperty("disabled", false),
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("редактор комментария", () => {
  it("рисует пустую форму и форму ответа", () => {
    stubFetch({});
    const fresh = render(<CommentComposer postId="p-1" viewer={VIEWER} onPosted={vi.fn()} labels={labels} />);
    expect(fresh.container.innerHTML).toMatchSnapshot("новая ветка");
    fresh.unmount();
    const reply = render(
      <CommentComposer postId="p-1" viewer={VIEWER} parentId="c-1" placeholder="Ответ Борису" onPosted={vi.fn()} labels={labels} />,
    );
    expect(reply.container.innerHTML).toMatchSnapshot("ответ");
  });

  it("прикладывает файлы, называет отказ модерации и снимает чип", async () => {
    const calls = stubFetch({
      "/api/v1/media/upload?purpose=comment": [
        { status: 201, body: { attachment_id: "a-1", size: 2048 } },
        { status: 422, body: { error: { message: "На картинке текст" } } },
        { status: 201, body: { size: 3_000_000 } },
        { status: 201, body: { attachment_id: "a-2", size: 3_000_000 } },
      ],
    });
    const { container } = render(<CommentComposer postId="p-1" viewer={VIEWER} onPosted={vi.fn()} labels={labels} />);
    upload(container, files("one.png", "two.png", "three.png"));
    await screen.findByText("one.png");
    await idle(container);
    expect(container.innerHTML).toMatchSnapshot("после первой загрузки");
    expect(document.body.textContent).toContain("На картинке текст");

    upload(container, files("big.png"));
    await screen.findByText("big.png");
    await idle(container);
    fireEvent.click(screen.getByRole("button", { name: "«removeFile» one.png" }));
    expect(container.innerHTML).toMatchSnapshot("после снятия");
    expect(calls).toMatchSnapshot();
  });

  it("не берёт больше пяти вложений", async () => {
    let next = 0;
    const replies = Array.from({ length: 7 }, () => ({ status: 201, body: { attachment_id: `a-${(next += 1)}`, size: 10 } }));
    const calls = stubFetch({ "/api/v1/media/upload?purpose=comment": replies });
    const { container } = render(<CommentComposer postId="p-1" viewer={VIEWER} onPosted={vi.fn()} labels={labels} />);
    upload(container, files("1.png", "2.png", "3.png", "4.png", "5.png", "6.png"));
    await screen.findByText("5.png");
    expect(screen.queryByText("6.png")).toBeNull();
    expect(document.body.textContent).toContain("«tooManyFiles»");
    upload(container, files("7.png"));
    expect(calls).toHaveLength(5);
  });

  it("отправляет текст с вложениями и чистит форму", async () => {
    const onPosted = vi.fn();
    const calls = stubFetch({
      "/api/v1/media/upload?purpose=comment": [{ status: 201, body: { attachment_id: "a-1", size: 10 } }],
      "/api/v1/posts/p-1/comments?locale=ru": [{ status: 201, body: { id: "c-9", status: "approved" } }],
    });
    const { container } = render(
      <CommentComposer postId="p-1" viewer={VIEWER} parentId="c-1" onPosted={onPosted} labels={labels} />,
    );
    upload(container, files("one.png"));
    await screen.findByText("one.png");
    await idle(container);
    const field = screen.getByRole("textbox");
    field.innerHTML = "<p>Привет, <b>мир</b></p>";
    await act(async () => {
      fireEvent.submit(container.querySelector("form") as HTMLFormElement);
    });
    await waitFor(() => expect(onPosted).toHaveBeenCalledTimes(1));
    expect(field.innerHTML).toBe("");
    expect(container.innerHTML).toMatchSnapshot();
    expect(document.body.textContent).toContain("«published»");
    expect(calls).toMatchSnapshot();
  });

  it("показывает отказ сервера при отправке", async () => {
    stubFetch({ "/api/v1/posts/p-1/comments?locale=ru": [{ status: 422, body: { error: { message: "Слишком резко" } } }] });
    const onPosted = vi.fn();
    const { container } = render(<CommentComposer postId="p-1" viewer={VIEWER} onPosted={onPosted} labels={labels} />);
    screen.getByRole("textbox").innerHTML = "<p>Текст</p>";
    await act(async () => {
      fireEvent.submit(container.querySelector("form") as HTMLFormElement);
    });
    await waitFor(() => expect(document.body.textContent).toContain("Слишком резко"));
    expect(onPosted).not.toHaveBeenCalled();
  });
});
