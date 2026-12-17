import type { MetricId, NullReason } from "../api/client";

export const CORE_METRICS = [
  "revenue",
  "operating_income",
  "net_income",
  "total_assets",
  "total_liabilities",
  "cash",
] as const satisfies readonly MetricId[];

const METRIC_LABELS: Record<MetricId, string> = {
  revenue: "Revenue",
  operating_income: "Operating income",
  net_income: "Net income",
  total_assets: "Total assets",
  total_liabilities: "Total liabilities",
  cash: "Cash",
  total_equity: "Total equity",
  liabilities_and_equity: "Liabilities and equity",
};
/** Income statement metrics cover a year; the others are a balance sheet date. */
export const coversYear = (metric: MetricId) =>
  metric === "revenue" || metric === "operating_income" || metric === "net_income";

export const metricLabel = (metric: MetricId) => METRIC_LABELS[metric];

const NULL_REASONS: Record<NullReason, { short: string; long: string }> = {
  not_reported: {
    short: "Not reported",
    long: "The filing tags no concept that maps to this metric.",
  },
  conflict: {
    short: "Conflict",
    long: "The filing gives different values for it, so none was chosen.",
  },
  no_exchange_rate: {
    short: "No EUR rate",
    long: "No ECB rate covers this period. It has a value in the reporting currency.",
  },
};
export const nullReason = (reason: NullReason | null) =>
  reason ? NULL_REASONS[reason] : { short: "No value", long: "No value." };

// A real minus sign, as wide as a digit.
const minus = (text: string) => text.replace("-", "−");

/** 391035000000 as 391.0B and 1193000000 as 1.19B: three or four digits. */
export function compact(value: number): string {
  const units: [number, string][] = [
    [1e12, "T"],
    [1e9, "B"],
    [1e6, "M"],
    [1e3, "K"],
  ];
  for (const [size, unit] of units) {
    const scaled = value / size;
    // From 999.95 of the unit below, one decimal would round up to 1,000.0.
    if (Math.abs(scaled) >= 0.99995)
      return minus(scaled.toFixed(Math.abs(scaled) < 9.995 ? 2 : 1)) + unit;
  }
  return minus(String(value));
}

/** Axis ticks: no decimals they do not need. */
export const tick = (value: number) =>
  compact(value).replace(/\.(\d*?)0+(?=\D|$)/, (_, kept: string) =>
    kept ? `.${kept}` : "",
  );

export const exact = (value: number) =>
  minus(value.toLocaleString("en-US", { maximumFractionDigits: 2 }));

/** The change from one value to another, e.g. +0.9%; null from zero. */
export function change(from: number, to: number): string | null {
  if (from === 0) return null;
  const percent = ((to - from) / Math.abs(from)) * 100;
  const digits = Math.abs(percent) < 0.1 ? 2 : 1;
  return (percent > 0 ? "+" : "") + minus(percent.toFixed(digits)) + "%";
}

const DATE = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
export const day = (iso: string) => DATE.format(new Date(`${iso}T00:00:00Z`));

const COUNTRIES = new Intl.DisplayNames(["en"], { type: "region" });
export const country = (code: string | null) =>
  code ? (COUNTRIES.of(code) ?? code) : "–";
