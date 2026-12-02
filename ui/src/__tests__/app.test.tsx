import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { hours, pkg } from "../lib/format";
import fixture from "./fixture.json";

afterEach(() => vi.restoreAllMocks());
const ok = (body: unknown = fixture) => new Response(JSON.stringify(body));

describe("dashboard", () => {
  it("shows a skeleton, then every section", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(ok());
    render(<App />);
    expect(screen.getAllByLabelText("Loading results").length).toBeGreaterThan(0);
    for (const h of [/What the landlord sent/, /Three ways/, /Where the recommended/, /What each part/, /Contractor quotes/, /2026 rules/]) {
      expect(await screen.findByRole("heading", { name: h })).toBeTruthy();
    }
    expect(screen.getByRole("img", { name: /^This engine: promised/ })).toBeTruthy();
  });

  it("switches buildings", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(ok());
    render(<App />);
    const tabs = await screen.findAllByRole("tab");
    fireEvent.click(tabs[tabs.length - 1]!);
    await waitFor(() => expect(tabs[tabs.length - 1]!.getAttribute("aria-selected")).toBe("true"));
  });

  it("shows an empty state when there is no example building", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(ok({ ...fixture, stories: [] }));
    render(<App />);
    expect(await screen.findByText("No example building in this run")).toBeTruthy();
  });

  it("explains a failed load and retries", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(new Response("", { status: 500 })).mockResolvedValue(ok());
    render(<App />);
    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
    fireEvent.click(screen.getByText("Try again"));
    expect(await screen.findByRole("heading", { name: /Three ways/ })).toBeTruthy();
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it("formats packages and times the way people say them", () => {
    expect(pkg([])).toBe("do nothing");
    expect(pkg(["roof", "heat_pump"])).toBe("roof insulation + heat pump");
    expect(hours(0.01)).toBe("1 min");
    expect(hours(336)).toBe("14 days");
  });
});
