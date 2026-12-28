import { act, cleanup, createEvent, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { DeleteAccount } from "@/app/settings/delete-account";
import type * as Api from "@/components/shell/api";
import { api } from "@/components/shell/api";
import { signOut } from "@/components/shell/auth/auth";
import { openPage } from "@/components/shell/open-page";

vi.mock("@/components/shell/api", async (original) => ({
  ...(await original<typeof Api>()),
  api: { POST: vi.fn() },
}));
vi.mock("@/components/shell/auth/auth", () => ({ signOut: vi.fn() }));
vi.mock("@/components/shell/open-page", () => ({ openPage: vi.fn() }));

const POST = vi.mocked(api.POST) as unknown as ReturnType<typeof vi.fn>;
let answer: (result: unknown) => void;

beforeEach(() => {
  // jsdom has the dialog element, but not what opens and closes it.
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
    fireEvent(this, new Event("close"));
  };
  POST.mockReset().mockImplementation(() => new Promise((resolve) => (answer = resolve)));
  vi.mocked(openPage).mockReset();
});

afterEach(cleanup);

const dialog = () => screen.getByRole("dialog", { hidden: true }) as HTMLDialogElement;
const isOpen = () => dialog().hasAttribute("open");
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name, hidden: true }));

/** What a browser does on Escape: nothing if closedby is "none", else it asks, and closes unless told not to. */
function pressEscape() {
  if (dialog().getAttribute("closedby") === "none") return;
  const cancel = createEvent("cancel", dialog(), { cancelable: true });
  fireEvent(dialog(), cancel);
  if (!cancel.defaultPrevented) dialog().close();
}

function sendDeletion() {
  press("Delete account");
  const email = screen.getByLabelText("Type your email to confirm");
  fireEvent.change(email, { target: { value: "robin@example.com" } });
  press("Delete my account");
}

test("before deletion is sent, Cancel and Escape close the dialog", () => {
  render(<DeleteAccount />);
  for (const leave of [() => press("Cancel"), pressEscape]) {
    press("Delete account");
    expect(isOpen()).toBe(true);
    leave();
    expect(isOpen()).toBe(false);
  }
  expect(POST).not.toHaveBeenCalled();
});

test("once deletion is sent, Cancel and Escape leave the dialog open until the account is gone", async () => {
  render(<DeleteAccount />);
  sendDeletion();
  expect(POST).toHaveBeenCalledOnce();

  press("Cancel");
  expect(isOpen()).toBe(true);
  pressEscape();
  expect(isOpen()).toBe(true);
  // Chrome closes on a second Escape whatever the cancel handler says, unless closedby is "none".
  expect(dialog().getAttribute("closedby")).toBe("none");
  // Browsers without closedby still ask, and are told not to close.
  expect(fireEvent(dialog(), createEvent("cancel", dialog(), { cancelable: true }))).toBe(false);

  await act(async () => answer({ response: new Response(null, { status: 204 }) }));
  expect(signOut).toHaveBeenCalledOnce();
  expect(openPage).toHaveBeenCalledWith("/auth/sign-in?notice=deleted");
  press("Cancel");
  expect(isOpen()).toBe(true);
});

test("after a refused deletion the dialog can be closed again", async () => {
  render(<DeleteAccount />);
  sendDeletion();
  const detail = "Type the email of this account to delete it.";
  await act(async () => answer({ error: { detail }, response: new Response("{}", { status: 422 }) }));

  expect(screen.getByRole("alert").textContent).toBe(detail);
  press("Cancel");
  expect(isOpen()).toBe(false);
});
