import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Draft } from "@/features/admin/lib/project-draft";

import { ProjectForm } from "./ProjectForm";

/**
 * Форма проекта в админке: характеризационный набор.
 *
 * Снимки фиксируют разметку создания и правки, с логотипом и без, а вызовы
 * обработчиков — что форма отдаёт наверх. Снято до разреза компонента.
 */

const DRAFT: Draft = {
  slug: "whisperer",
  name: "Whisperer",
  href: "https://example.com",
  logo_url: "/projects/whisperer.webp",
  since_year: "2024",
  summary_ru: "Кратко",
  summary_en: "Short",
  stack: "Python, Go",
  position: "1",
  is_published: true,
};

function show(draft: Draft, flags: { isNew: boolean; isSaving: boolean; isUploading: boolean }) {
  const handlers = { onChange: vi.fn(), onUpload: vi.fn(), onSubmit: vi.fn(), onCancel: vi.fn() };
  const view = render(<ProjectForm draft={draft} {...flags} {...handlers} />);
  return { ...view, handlers };
}

afterEach(cleanup);

describe("форма проекта", () => {
  it("рисует создание с загрузкой логотипа и правку без логотипа", () => {
    const created = show(DRAFT, { isNew: true, isSaving: false, isUploading: true });
    expect(created.container.innerHTML).toMatchSnapshot("создание");
    created.unmount();
    const edited = show({ ...DRAFT, logo_url: "", is_published: false }, { isNew: false, isSaving: true, isUploading: false });
    expect(edited.container.innerHTML).toMatchSnapshot("правка");
  });

  it("отдаёт наверх правки полей, файл, отправку и отмену", () => {
    const { container, handlers } = show(DRAFT, { isNew: false, isSaving: false, isUploading: false });
    fireEvent.change(screen.getByLabelText("Название"), { target: { value: "Шёпот" } });
    fireEvent.change(screen.getByLabelText("Адрес логотипа"), { target: { value: "/projects/x.webp" } });
    fireEvent.click(screen.getByRole("checkbox"));
    const file = new File(["png"], "logo.png", { type: "image/png" });
    fireEvent.change(container.querySelector("#project-logo") as HTMLInputElement, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    fireEvent.click(screen.getByRole("button", { name: "Отмена" }));
    expect(handlers.onChange.mock.calls).toMatchSnapshot();
    expect(handlers.onUpload).toHaveBeenCalledWith(file);
    expect(handlers.onSubmit).toHaveBeenCalledTimes(1);
    expect(handlers.onCancel).toHaveBeenCalledTimes(1);
  });
});
