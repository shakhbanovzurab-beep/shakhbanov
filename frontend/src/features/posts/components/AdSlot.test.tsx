import { act, cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const renderRsya = vi.fn();
vi.mock("@/features/legal/lib/tracker-loaders", () => ({ renderRsya }));

const { AdSlot } = await import("./AdSlot");

/** ResizeObserver, которым тест управляет сам: jsdom раскладки не считает. */
let notify: () => void = () => undefined;
class ManualResizeObserver {
  constructor(callback: () => void) {
    notify = callback;
  }
  observe() {}
  disconnect() {
    notify = () => undefined;
  }
}

function setWidth(node: Element, width: number) {
  Object.defineProperty(node, "offsetWidth", { configurable: true, value: width });
}

describe("AdSlot", () => {
  beforeEach(() => {
    renderRsya.mockClear();
    vi.stubGlobal("ResizeObserver", ManualResizeObserver);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("в скрытой колонке не показывает, в видимой — показывает один раз в свой контейнер", () => {
    const { container } = render(<AdSlot blockId="R-A-2669465-24" />);
    const slot = container.firstElementChild as HTMLElement;
    expect(slot.id).toMatch(/^yandex_rtb_R-A-2669465-24-[\w-]+$/);

    setWidth(slot, 0);
    act(() => notify());
    expect(renderRsya).not.toHaveBeenCalled();

    setWidth(slot, 280);
    act(() => notify());
    act(() => notify());
    expect(renderRsya).toHaveBeenCalledOnce();
    expect(renderRsya).toHaveBeenCalledWith("R-A-2669465-24", slot.id);
  });
});
