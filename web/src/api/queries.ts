import { keepPreviousData, QueryClient, useQuery } from "@tanstack/react-query";
import {
  ApiError,
  get,
  type Company,
  type Comparison,
  type CoverageCell,
  type Currency,
  type Financials,
  type History,
  type Lineage,
  type Metric,
  type MetricId,
} from "./client";

export const createQueryClient = () =>
  new QueryClient({
    defaultOptions: {
      queries: {
        // As long as the API keeps its own answers.
        staleTime: 5 * 60 * 1000,
        refetchOnWindowFocus: false,
        // A stopped warehouse may need a second try; a wrong address does not.
        retry: (failures, error) =>
          failures < 1 && error instanceof ApiError && error.status === 503,
      },
    },
  });

export const useCompanies = () =>
  useQuery({
    queryKey: ["companies"],
    queryFn: ({ signal }) => get<Company[]>("/companies", {}, signal),
  });

export const useMetrics = () =>
  useQuery({
    queryKey: ["metrics"],
    queryFn: ({ signal }) => get<Metric[]>("/metrics", {}, signal),
  });

export const useFinancials = (
  id: string,
  params: { from: number | null; as_of: string | null; currency: Currency },
) =>
  useQuery({
    queryKey: ["financials", id, params],
    queryFn: ({ signal }) =>
      get<Financials>(`/companies/${id}/financials`, params, signal),
    // Keep the page while a filter changes, but not from one company to another.
    placeholderData: (previous) => (previous?.company.id === id ? previous : undefined),
  });

export const useHistory = (
  id: string | undefined,
  params: { metric?: MetricId; from: number | null; to?: number },
) =>
  useQuery({
    queryKey: ["history", id, params],
    queryFn: ({ signal }) => get<History>(`/companies/${id}/history`, params, signal),
    enabled: id !== undefined,
  });

export const useComparison = (params: {
  company: string[];
  metric: MetricId;
  from: number | null;
  currency: Currency;
}) =>
  useQuery({
    queryKey: ["compare", params],
    queryFn: ({ signal }) => get<Comparison>("/compare", params, signal),
    enabled: params.company.length >= 2,
    placeholderData: keepPreviousData,
  });

export const useCoverage = (params: { from: number | null }) =>
  useQuery({
    queryKey: ["coverage", params],
    queryFn: ({ signal }) => get<CoverageCell[]>("/coverage", params, signal),
    placeholderData: keepPreviousData,
  });

export const useLineage = (factId: string) =>
  useQuery({
    queryKey: ["lineage", factId],
    queryFn: ({ signal }) => get<Lineage>(`/facts/${factId}/lineage`, {}, signal),
  });
