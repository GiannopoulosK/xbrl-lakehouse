import { describe, expect, it } from "vitest";
import type { ValueVersion } from "../api/client";
import { change, compact, tick } from "./format";
import { revisions } from "./revisions";
import { niceTicks, yearSpan } from "./scale";
import { assignSlots } from "./slots";

describe("compact", () => {
  it.each([
    [391035000000, "391.0B"],
    [1193000000, "1.19B"],
    [-92645000, "−92.6M"],
    [-2300000, "−2.30M"],
    [999_960_000, "1.00B"],
    [9_996_000_000, "10.0B"],
    [0, "0"],
    [950, "950"],
  ])("%d is %s", (value, text) => expect(compact(value)).toBe(text));
});

it.each([
  [1_500_000_000, "1.5B"],
  [2_000_000_000, "2B"],
  [500_000_000, "500M"],
  [-250_000_000, "−250M"],
  [0, "0"],
])("the tick %d is %s", (value, text) => expect(tick(value)).toBe(text));

describe("change", () => {
  it("is positive when a loss shrinks", () => {
    expect(change(-93487000, -92645000)).toBe("+0.9%");
  });
  it("keeps small changes visible", () => expect(change(10000, 9995)).toBe("−0.05%"));
  it("has no percentage from zero", () => expect(change(0, 5)).toBeNull());
});

describe("niceTicks", () => {
  it("covers the data and zero with round steps", () => {
    expect(niceTicks([1.19e9, 6.5e8])).toEqual([0, 5e8, 1e9, 1.5e9]);
    const ticks = niceTicks([-432e6, 371e6]);
    expect(ticks).toContain(0);
    expect(ticks[0]).toBeLessThanOrEqual(-432e6);
    expect(ticks.at(-1)).toBeGreaterThanOrEqual(371e6);
  });
  it("works without data", () => expect(niceTicks([])).toEqual([0, 1]));
});

it("shows a year without data", () => {
  expect(yearSpan([2022, 2019])).toEqual([2019, 2020, 2021, 2022]);
});

describe("assignSlots", () => {
  it("keeps the colours of the companies that stay", () => {
    const three = assignSlots(["a", "b", "c"], new Map());
    const two = assignSlots(["b", "c"], three);
    expect([...two]).toEqual([
      ["b", 2],
      ["c", 3],
    ]);
    expect(assignSlots(["b", "c", "d"], two).get("d")).toBe(1);
  });
});

const version = (changes: Partial<ValueVersion>): ValueVersion => ({
  fact_id: "f",
  metric: "revenue",
  fiscal_year: 2024,
  period_end: "2024-12-31",
  version: 1,
  value: 100,
  currency: "USD",
  null_reason: null,
  value_changed: false,
  is_own_year: true,
  form_type: "10-K",
  is_amendment: false,
  accession_number: "a",
  filed_date: "2025-02-01",
  filing_url: null,
  ...changes,
});

describe("revisions", () => {
  it("lists only values that changed, with the first and the last", () => {
    const found = revisions([
      version({ value: null, null_reason: "not_reported" }),
      version({ version: 2, value: 100 }),
      version({
        version: 3,
        value: 110,
        value_changed: true,
        filed_date: "2026-02-01",
      }),
      version({ version: 4, value: 110, filed_date: "2027-02-01" }),
      version({ metric: "cash", value: 5 }),
    ]);
    expect(found).toHaveLength(1);
    expect(found[0]?.original.value).toBe(100);
    expect(found[0]?.latest.version).toBe(3);
  });
});
