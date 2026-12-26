import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { getDictionary } from "@/shared/i18n/dictionary";

import { stubApi, USER } from "./account.samples";
import { DeleteAccount } from "./DeleteAccount";

/**
 * Удаление аккаунта: читатель, входящий через Яндекс или VK ID, подтверждает
 * его одной своей почтой, остальные — почтой и кодом из письма.
 */

const replace = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace, refresh: vi.fn() }),
}));

const t = getDictionary("ru");

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  replace.mockClear();
});

function open(serviceLogin: boolean) {
  render(<DeleteAccount user={{ ...USER, service_login: serviceLogin }} locale="ru" />);
  fireEvent.click(screen.getByRole("button", { name: t.deleteAccountStart }));
  fireEvent.change(screen.getByLabelText(t.deleteConfirmPhrase), { target: { value: USER.email } });
}

describe("удаление аккаунта", () => {
  it("входящему через сервис хватает своей почты — кода не спрашивают", async () => {
    const calls = stubApi({ "DELETE /me": null });
    open(true);

    expect(screen.getByText(t.deleteAccountServiceHint)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: t.deleteAccountConfirm }));

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
    expect(calls).toEqual([{ method: "DELETE", path: "/me", body: { confirmation: USER.email } }]);
  });

  it("остальным одной почты мало — кнопка ждёт кода из письма", () => {
    stubApi({});
    open(false);

    expect(screen.queryByText(t.deleteAccountServiceHint)).toBeNull();
    expect(screen.getByRole("button", { name: t.deleteAccountConfirm })).toHaveProperty("disabled", true);
  });
});
