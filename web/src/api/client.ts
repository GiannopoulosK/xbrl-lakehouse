import type { components } from "./schema";

type Schemas = components["schemas"];
export type Company = Schemas["Company"];
export type Comparison = Schemas["Comparison"];
export type ComparedValue = Schemas["ComparedValue"];
export type CoverageCell = Schemas["CoverageCell"];
export type Currency = Schemas["CurrencyChoice"];
export type Financials = Schemas["Financials"];
export type FinancialValue = Schemas["FinancialValue"];
export type History = Schemas["History"];
export type Lineage = Schemas["Lineage"];
export type Metric = Schemas["Metric"];
export type MetricId = Schemas["CanonicalMetric"];
export type NullReason = Schemas["ValueNullReason"];
export type ValueVersion = Schemas["ValueVersion"];

// What to do about it differs: a visitor of the deployed site cannot start it.
const NO_ANSWER = import.meta.env.DEV
  ? "The API is not running. Start it with make api."
  : "The site did not answer. Try again in a moment.";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

type Params = Record<string, string | number | readonly string[] | null | undefined>;

/** A GET on the API. Empty parameters are left out; a list repeats its name. */
export async function get<T>(
  path: string,
  params: Params = {},
  signal?: AbortSignal,
): Promise<T> {
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(params)) {
    for (const item of Array.isArray(value) ? value : [value]) {
      if (item !== null && item !== undefined && item !== "")
        query.append(name, String(item));
    }
  }
  const url = `/api${path}${query.size ? `?${query}` : ""}`;
  const response = await fetch(url, { signal }).catch((error: unknown) => {
    if (signal?.aborted) throw error;
    throw new ApiError(0, NO_ANSWER);
  });
  if (!response.ok) throw new ApiError(response.status, await reason(response));
  return (await response.json()) as T;
}

async function reason(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null);
  if (body && typeof body === "object" && "detail" in body) {
    if (typeof body.detail === "string") return body.detail;
    if (response.status === 422) return "The address has a value the API rejects.";
  }
  // Vite's proxy answers 500 with no body when nothing listens behind it.
  return response.status === 500 ? NO_ANSWER : `The API answered ${response.status}.`;
}
