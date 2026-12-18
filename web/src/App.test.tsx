import { QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { createQueryClient } from "./api/queries";
import type { ComparedValue, Company, FinancialValue } from "./api/client";

const APPLE = "0000320193";
const NOVO = "549300DAQ1CVT6CXN342";

const company = (id: string, name: string, standard: string): Company => ({
  id,
  name,
  filer_name: name,
  ticker: name.slice(0, 4).toUpperCase(),
  country: standard === "us-gaap" ? "US" : "DK",
  reporting_standard: standard,
  fiscal_year_end: "0930",
  industry: null,
});
const COMPANIES = [
  company(APPLE, "Apple Inc.", "us-gaap"),
  company(NOVO, "Novo Nordisk A/S", "ifrs-full"),
];

const VALUE = {
  metric: "revenue",
  fiscal_year: 2024,
  period_type: "duration",
  period_start: "2024-01-01",
  period_end: "2024-12-31",
  value: 110e9,
  currency: "USD",
  null_reason: null,
  is_revised: true,
  eur_rate: 1.1,
  rate_basis: "average",
  accession_number: "acc",
  filed_date: "2025-02-01",
  filing_url: null,
  fact_id: "fact-1",
} as const satisfies Omit<ComparedValue, "company_id">;
const revenue: FinancialValue = { ...VALUE, form_type: "10-K", original_value: 100e9 };
const missing: FinancialValue = {
  ...revenue,
  metric: "net_income",
  value: null,
  currency: null,
  null_reason: "not_reported",
  is_revised: false,
  original_value: null,
  fact_id: "fact-2",
};

let requests: string[];
let answers: Record<string, unknown>;

beforeEach(() => {
  requests = [];
  answers = {
    "/api/companies": COMPANIES,
    "/api/metrics": [],
    [`/api/companies/${APPLE}/financials`]: {
      company: COMPANIES[0],
      as_of: null,
      values: [revenue, missing],
    },
  };
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      requests.push(url);
      const body = answers[url.split("?")[0] ?? ""];
      return Promise.resolve(
        body === undefined
          ? Response.json({ detail: "The data warehouse is down" }, { status: 404 })
          : Response.json(body),
      );
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const open = (path: string) =>
  render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );

it("finds a company by country", async () => {
  open("/");
  await screen.findByText("Apple Inc.");
  await userEvent.type(screen.getByRole("searchbox"), "denmark");
  expect(screen.queryByText("Apple Inc.")).toBeNull();
  expect(screen.getByText("Novo Nordisk A/S")).toBeTruthy();
});

it("shows values, revisions and the reason for a missing value", async () => {
  open(`/companies/${APPLE}`);
  const table = within(await screen.findByRole("table"));
  const value = table.getByRole("link", { name: /110.0B/ });
  expect(value.getAttribute("href")).toBe("/facts/fact-1");
  expect(value.title).toContain("Revised +10.0% from 100,000,000,000");
  expect(table.getByRole("link", { name: "Not reported" })).toBeTruthy();
});

it("opens on what the site is and where to start", async () => {
  open("/");
  const intro = within(await screen.findByRole("region", { name: /as filed/ }));
  expect(await intro.findByText(/1 US and 1 EU companies/)).toBeTruthy();
  const links = intro.getAllByRole("link").map((a) => a.getAttribute("href"));
  expect(links).toContain("/coverage");
  expect(links.some((href) => href?.startsWith("/facts/"))).toBe(true);
});

it("asks the API for the filters in the address", async () => {
  open(`/companies/${APPLE}?years=all&currency=EUR&as_of=2025-06-30`);
  await screen.findByRole("table");
  expect(requests).toContain(
    `/api/companies/${APPLE}/financials?as_of=2025-06-30&currency=EUR`,
  );
  expect(screen.getByText(/made public by 30 Jun 2025/)).toBeTruthy();
});

it("says so when no company has the ID", async () => {
  open("/companies/0000000001");
  expect(await screen.findByText(/No company has this ID/)).toBeTruthy();
});

it("shows the API's error with a way to try again", async () => {
  answers = {};
  open("/");
  expect((await screen.findByRole("alert")).textContent).toContain("warehouse is down");
  answers = { "/api/companies": COMPANIES };
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Apple Inc.")).toBeTruthy();
});

it("does not chart amounts in different currencies together", async () => {
  const compared = (company_id: string, currency: string) => ({
    ...VALUE,
    company_id,
    currency,
  });
  const path = `/compare?company=${APPLE}&company=${NOVO}`;
  answers["/api/compare"] = {
    companies: COMPANIES,
    values: [compared(APPLE, "USD"), compared(NOVO, "DKK")],
  };
  open(`${path}&currency=reporting`);
  expect(await screen.findByText(/report in USD, DKK/)).toBeTruthy();
  expect(screen.queryByRole("img")).toBeNull();
  cleanup();

  answers["/api/compare"] = {
    companies: COMPANIES,
    values: [compared(APPLE, "EUR"), compared(NOVO, "EUR")],
  };
  open(path);
  expect(await screen.findByRole("img", { name: /Revenue of Apple/ })).toBeTruthy();
});
