import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ExportLinks } from "@/app/settings/export-links";
import { ProfileForm } from "@/app/settings/profile-form";
import { SignInSessions } from "@/app/settings/sign-in-sessions";
import type * as Api from "@/components/shell/api";
import { api, type Profile } from "@/components/shell/api";
import { deviceName } from "@/components/shell/device-name";
import { ProfileProvider } from "@/components/shell/profile";
import { showTime, timeZones } from "@/components/shell/time";

vi.mock("@/components/shell/api", async (original) => ({
  ...(await original<typeof Api>()),
  api: { GET: vi.fn(), PATCH: vi.fn() },
}));

const GET = vi.mocked(api.GET) as unknown as ReturnType<typeof vi.fn>;
const PATCH = vi.mocked(api.PATCH) as unknown as ReturnType<typeof vi.fn>;
const ok = (data: unknown) => Promise.resolve({ data, response: new Response("{}") });
const refused = (detail: string) =>
  Promise.resolve({ error: { detail }, response: new Response("{}", { status: 422 }) });

let stored: Profile;
const sessions = [
  { id: "2", device: "Tablet browser", signed_in_at: "2026-12-28T09:05:00Z", current: false },
  { id: "1", device: null, signed_in_at: "2026-12-27T22:40:00Z", current: true },
];

beforeEach(() => {
  stored = {
    name: "Robin Vale",
    time_zone: "Europe/Berlin",
    language: "en",
    week_start_day: "monday",
    work_start: "09:00",
    work_end: "17:00",
  };
  GET.mockReset().mockImplementation((path: string) => ok(path === "/v1/profile" ? stored : sessions));
  PATCH.mockReset().mockImplementation((_path: string, { body }: { body: Partial<Profile> }) =>
    ok((stored = { ...stored, ...body })),
  );
});

afterEach(cleanup);

const settings = () =>
  render(
    <ProfileProvider>
      <ProfileForm />
      <SignInSessions />
    </ProfileProvider>,
  );
const field = async (label: string) => (await screen.findByLabelText(label)) as HTMLInputElement;
const change = async (label: string, value: string) =>
  fireEvent.change(await field(label), { target: { value } });
const save = () => fireEvent.click(screen.getByRole("button", { name: "Save" }));

test("the browser's time zone is saved when the profile has none, and only then", async () => {
  settings();
  await field("Time zone");
  expect(PATCH).not.toHaveBeenCalled();
  cleanup();

  stored = { ...stored, time_zone: null };
  settings();
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  expect((await field("Time zone")).value).toBe(zone);
  expect(PATCH.mock.calls).toEqual([["/v1/profile", { body: { time_zone: zone } }]]);
});

test("saving a new time zone changes the times on the page, not the UTC values", async () => {
  settings();
  const times = async () =>
    (await within(await screen.findByRole("list", { name: "Sign-in Sessions" })).findAllByRole("time")).map(
      (t) => [t.getAttribute("datetime"), t.textContent],
    );
  expect(await times()).toEqual([
    ["2026-12-28T09:05:00Z", "28 Dec 2026, 10:05"],
    ["2026-12-27T22:40:00Z", "27 Dec 2026, 23:40"],
  ]);
  await change("Time zone", "Asia/Kolkata");
  save();
  await screen.findByText("Saved");
  expect(await times()).toEqual([
    ["2026-12-28T09:05:00Z", "28 Dec 2026, 14:35"],
    ["2026-12-27T22:40:00Z", "28 Dec 2026, 04:10"],
  ]);
});

test("working hours that don't end after they start are explained and not sent", async () => {
  settings();
  await change("Work starts", "18:00");
  save();
  expect((await screen.findByRole("alert")).textContent).toBe("Working hours must end after they start.");
  expect(PATCH).not.toHaveBeenCalled();
  expect((await field("Work starts")).value).toBe("18:00");
});

test("a refusal from the API is shown and keeps what was typed", async () => {
  settings();
  await change("Name", "Robin Reed");
  PATCH.mockImplementationOnce(() => refused("Enter a name to show in HowSure."));
  save();
  expect((await screen.findByRole("alert")).textContent).toBe("Enter a name to show in HowSure.");
  expect((await field("Name")).value).toBe("Robin Reed");
});

test("a profile that can't be loaded can be asked for again", async () => {
  GET.mockImplementationOnce(() => Promise.reject(new TypeError("fetch failed")));
  render(
    <ProfileProvider>
      <ProfileForm />
    </ProfileProvider>,
  );
  fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
  expect((await field("Name")).value).toBe("Robin Vale");
});

test("an export is fetched as the signed-in person and saved as a file", async () => {
  const file = new Blob(["{}"]);
  GET.mockImplementation(() => ok(file));
  const saved: string[] = [];
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    saved.push(`${this.download} ${this.href}`);
  });
  URL.createObjectURL = vi.fn(() => "blob:export");
  render(<ExportLinks />);
  fireEvent.click(screen.getByRole("link", { name: "Export as CSV" }));
  await vi.waitFor(() => expect(saved).toEqual(["howsure-export.zip blob:export"]));
  expect(GET).toHaveBeenCalledWith("/v1/export", { params: { query: { format: "csv" } }, parseAs: "blob" });
  expect(URL.createObjectURL).toHaveBeenCalledWith(file);
  vi.restoreAllMocks();
});

test("devices are named by browser and system when they can be told", () => {
  const chrome = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0";
  const safari = "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) AppleWebKit/605.1.15 Version/19.0";
  expect(deviceName(`${chrome} Safari/537.36`)).toBe("Chrome on Windows");
  expect(deviceName(`${chrome} Safari/537.36 Edg/140.0`)).toBe("Edge on Windows");
  expect(deviceName(`${safari} Mobile/15E148 Safari/604.1`)).toBe("Safari on iPhone");
  expect(deviceName("Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0")).toBe(
    "Firefox on Linux",
  );
  expect(deviceName("Laptop browser")).toBe("Laptop browser");
  expect(deviceName(null)).toBe("Unknown device");
});

test("the time zones offer today's names and the saved one", () => {
  const zones = timeZones("Asia/Calcutta");
  for (const zone of ["Asia/Kolkata", "Europe/Berlin", "Asia/Calcutta"])
    expect(zones.filter((z) => z === zone)).toEqual([zone]);
  expect(zones).toEqual([...zones].sort());
  expect(showTime("2026-12-28T00:15:00Z", "America/New_York")).toBe("27 Dec 2026, 19:15");
});
