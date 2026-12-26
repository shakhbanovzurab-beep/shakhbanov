import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ComponentProps } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Comment } from "@/shared/api/activity-types";

import { CommentThread } from "./CommentThread";

/**
 * Ветка обсуждения как её видит читатель: характеризационный набор.
 *
 * Снимки фиксируют разметку дерева для гостя и для вошедшего, голоса, правку
 * на месте, удаление с вопросом и ушедшие запросы до разреза компонента.
 * Подписи — имена своих ключей, чтобы снимок не зависел от словаря.
 */

type Labels = ComponentProps<typeof CommentThread>["labels"];
const labels = new Proxy({} as Labels, { get: (_, key) => `«${String(key)}»` });

function comment(id: string, patch: Partial<Comment> = {}): Comment {
  return {
    id,
    author: { id: "u-1", display_name: "Анна Читатель", slug: "anna", avatar_url: null, is_blog_author: false },
    body_html: `<p>Текст ${id} <b>жирно</b></p>`,
    created_at: "2026-02-10T23:30:00Z",
    depth: 0,
    ups: 2,
    downs: 0,
    is_mine: false,
    can_edit: false,
    my_vote: 0,
    is_top: false,
    attachments: [],
    replies: [],
    ...patch,
  };
}

const TREE = comment("c-1", {
  is_top: true,
  is_mine: true,
  can_edit: true,
  my_vote: 1,
  author: { id: "u-2", display_name: "Борис", slug: "boris", avatar_url: "/media/b.webp", is_blog_author: true },
  replies: [
    comment("c-2", {
      depth: 1,
      downs: 3,
      my_vote: -1,
      author: { id: null, display_name: "Гость Без Страницы", slug: null, avatar_url: null, is_blog_author: false },
      replies: [comment("c-3", { depth: 4, ups: 0 })],
    }),
  ],
});

type Call = { path: string; method: string; body: unknown };

function stubFetch(replies: Record<string, { status: number; body?: unknown }>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", (input: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ path: String(input), method, body: JSON.parse(String(init?.body ?? "null")) });
    const reply = replies[`${method} ${String(input)}`] ?? { status: 500 };
    return Promise.resolve(Response.json(reply.body ?? {}, { status: reply.status }));
  });
  return calls;
}

function show(isAuthenticated: boolean, extra: Partial<ComponentProps<typeof CommentThread>> = {}) {
  const handlers = { onReply: vi.fn(), onChanged: vi.fn() };
  const view = render(
    <ul>
      <CommentThread
        comment={TREE}
        labels={labels}
        isAuthenticated={isAuthenticated}
        loginHref="/auth?next=/blog/x/comments"
        authorHrefPrefix="/u"
        replyTo={null}
        replySlot={<p>форма ответа</p>}
        {...handlers}
        {...extra}
      />
    </ul>,
  );
  return { ...view, handlers };
}

/** Переход голоса или правки ещё идёт, пока на подвале стоит `data-pending`. */
async function settled(container: HTMLElement) {
  await waitFor(() => expect(container.querySelector("[data-pending]")).toBeNull());
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("ветка обсуждения", () => {
  it("рисует дерево для гостя и для вошедшего, с формой ответа на месте", () => {
    stubFetch({});
    expect(show(false).container.innerHTML).toMatchSnapshot("гость");
    cleanup();
    expect(show(true, { replyTo: "c-2", index: 2 }).container.innerHTML).toMatchSnapshot("вошедший, ответ c-2");
  });

  it("голосует, отменяет свой голос и говорит об отказе", async () => {
    const calls = stubFetch({ "POST /api/v1/comments/c-2/vote": { status: 200, body: { ups: 3, downs: 1, my_vote: 1 } } });
    const { container, handlers } = show(true);
    fireEvent.click(screen.getAllByRole("button", { name: "«up»" })[1]);
    await waitFor(() => expect(calls).toHaveLength(1));
    fireEvent.click(screen.getAllByRole("button", { name: "«up»" })[0]);
    await screen.findByText("«voteFailed»");
    fireEvent.click(screen.getAllByRole("button", { name: "«reply»" })[0]);
    expect(handlers.onReply).toHaveBeenCalledWith("c-1");
    await settled(container);
    expect(container.innerHTML).toMatchSnapshot();
    expect(calls).toMatchSnapshot();
  });

  it("правит на месте, показывает отказ и сохраняет", async () => {
    const replies: Record<string, { status: number; body?: unknown }> = {
      "PATCH /api/v1/comments/c-1": { status: 422, body: { error: { message: "Резко" } } },
    };
    const calls = stubFetch(replies);
    const { container, handlers } = show(true);
    fireEvent.click(screen.getByRole("button", { name: "«edit»" }));
    await waitFor(() => expect(screen.getAllByRole("textbox")[0].innerHTML).toContain("жирно"));
    expect(container.innerHTML).toMatchSnapshot("правка открыта");

    fireEvent.click(screen.getByRole("button", { name: "«save»" }));
    await screen.findByRole("alert");
    await settled(container);
    expect(container.innerHTML).toMatchSnapshot("отказ");

    replies["PATCH /api/v1/comments/c-1"] = { status: 200 };
    fireEvent.click(screen.getByRole("button", { name: "«save»" }));
    await waitFor(() => expect(handlers.onChanged).toHaveBeenCalledTimes(1));
    await settled(container);
    expect(container.innerHTML).toMatchSnapshot("сохранено");
    expect(calls).toMatchSnapshot();
  });

  it("удаляет только после вопроса и отменяет правку", async () => {
    const calls = stubFetch({ "DELETE /api/v1/comments/c-1": { status: 200 } });
    const { container, handlers } = show(true);
    fireEvent.click(screen.getByRole("button", { name: "«edit»" }));
    fireEvent.click(screen.getAllByRole("button", { name: "«cancel»" })[0]);
    fireEvent.click(screen.getByRole("button", { name: "«remove»" }));
    expect(container.innerHTML).toMatchSnapshot("вопрос");
    fireEvent.click(screen.getByRole("button", { name: "«cancel»" }));
    fireEvent.click(screen.getByRole("button", { name: "«remove»" }));
    await act(async () => {
      fireEvent.click(screen.getAllByRole("button", { name: "«remove»" })[0]);
    });
    await waitFor(() => expect(handlers.onChanged).toHaveBeenCalledTimes(1));
    expect(calls).toMatchSnapshot();
  });
});
