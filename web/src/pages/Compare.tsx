import { useState } from "react";
import { Link } from "react-router";
import type { Company, Comparison, Currency, MetricId } from "../api/client";
import { useCompanies, useComparison } from "../api/queries";
import { Segmented, YearsControl } from "../components/Controls";
import { LineChart } from "../components/LineChart";
import { Loaded } from "../components/Status";
import { YearTable } from "../components/YearTable";
import { Value } from "../components/Value";
import { CORE_METRICS, coversYear, metricLabel } from "../lib/format";
import { firstYear, useFilters, useTitle } from "../lib/hooks";
import { yearSpan } from "../lib/scale";
import { assignSlots, MAX_SERIES } from "../lib/slots";

export function Compare() {
  useTitle("Compare");
  const [params, set] = useFilters();
  const companies = useCompanies();
  const ids = [...new Set(params.getAll("company"))].slice(0, MAX_SERIES);
  const metric: MetricId =
    CORE_METRICS.find((m) => m === params.get("metric")) ?? "revenue";
  const currency: Currency =
    params.get("currency") === "reporting" ? "reporting" : "EUR";
  const query = useComparison({
    company: ids,
    metric,
    from: firstYear(params),
    currency,
  });

  // Kept between renders, so a company keeps its colour while others come and go.
  const [slots, setSlots] = useState(() => assignSlots(ids, new Map()));
  if (ids.length !== slots.size || ids.some((id) => !slots.has(id)))
    setSlots(assignSlots(ids, slots));

  const chosen = ids.flatMap((id) => companies.data?.find((c) => c.id === id) ?? []);
  const others = companies.data?.filter((c) => !ids.includes(c.id)) ?? [];

  return (
    <>
      <h1>Compare companies</h1>
      <div className="filters">
        <label className="field">
          Metric
          <select value={metric} onChange={(e) => set({ metric: e.target.value })}>
            {CORE_METRICS.map((m) => (
              <option key={m} value={m}>
                {metricLabel(m)}
              </option>
            ))}
          </select>
        </label>
        <YearsControl
          value={params.get("years")}
          onChange={(years) => set({ years })}
        />
        <Segmented
          label="Currency"
          value={currency}
          options={[
            ["EUR", "EUR"],
            ["reporting", "As reported"],
          ]}
          onChange={(value) => set({ currency: value === "EUR" ? null : value })}
        />
      </div>
      <div className="chips">
        {chosen.map((c) => (
          <span className="chip" key={c.id}>
            <span className={`key slot-${slots.get(c.id)}`} aria-hidden="true" />
            {c.name}
            <button
              type="button"
              aria-label={`Remove ${c.name}`}
              onClick={() => set({ company: ids.filter((id) => id !== c.id) })}
            >
              ×
            </button>
          </span>
        ))}
        {ids.length < MAX_SERIES ? (
          <select
            aria-label="Add a company"
            value=""
            disabled={!companies.data}
            onChange={(e) => set({ company: [...ids, e.target.value] })}
          >
            <option value="">Add a company</option>
            {others.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        ) : (
          <span className="muted">Up to {MAX_SERIES} companies at once</span>
        )}
      </div>
      {ids.length < 2 ? (
        <p className="status">
          {ids.length === 0
            ? "Add two or more companies, or "
            : "Add another company, or "}
          <Link to="/compare?company=0000320193&company=0000789019&company=724500Y6DUVHQD6OXN27">
            start with Apple, Microsoft and ASML
          </Link>
        </p>
      ) : (
        <Loaded query={query}>
          {(data) => (
            <Result
              data={data}
              metric={metric}
              // Until new data arrives, only the companies still chosen.
              companies={data.companies.filter((c) => ids.includes(c.id))}
              slots={slots}
            />
          )}
        </Loaded>
      )}
    </>
  );
}

function Result({
  data,
  metric,
  companies,
  slots,
}: {
  data: Comparison;
  metric: MetricId;
  companies: Company[];
  slots: ReadonlyMap<string, number>;
}) {
  const years = yearSpan(data.values.map((v) => v.fiscal_year));
  const rows = companies.map((company) => ({
    company,
    values: new Map(
      data.values
        .filter((v) => v.company_id === company.id)
        .map((v) => [v.fiscal_year, v]),
    ),
  }));
  const currencies = [
    ...new Set(
      rows.flatMap((r) => [...r.values.values()].flatMap((v) => v.currency ?? [])),
    ),
  ];
  if (years.length === 0)
    return <p className="status">No figures for these companies and years.</p>;
  const converted = data.values.some((v) => v.rate_basis && v.rate_basis !== "none");
  return (
    <>
      {currencies.length === 1 ? (
        <section className="card">
          <LineChart
            label={`${metricLabel(metric)} of ${companies.map((c) => c.name).join(", ")}`}
            years={years}
            unit={currencies[0] ?? ""}
            series={rows.map(({ company, values }) => ({
              id: company.id,
              name: company.name,
              short: company.ticker ?? company.name,
              slot: slots.get(company.id) ?? 1,
              values: new Map([...values].map(([year, v]) => [year, v.value])),
            }))}
          />
        </section>
      ) : (
        <p className="note">
          These companies report in {currencies.join(", ")}. Amounts in different
          currencies cannot share a chart: choose EUR to see one.
        </p>
      )}
      <YearTable
        years={years}
        corner="Company"
        className="numbers"
        caption={
          <>
            {metricLabel(metric)} by fiscal year
            {currencies.length === 1 && `, ${currencies[0]}`}
            {currencies.length === 1 && currencies[0] === "EUR" && converted
              ? coversYear(metric)
                ? ", at the ECB average rate of each year"
                : ", at the ECB rate of each balance sheet date"
              : ""}
            . Fiscal years end in different months.
          </>
        }
      >
        {rows.map(({ company, values }) => (
          <tr key={company.id}>
            <th scope="row">
              <Link to={`/companies/${company.id}`}>{company.name}</Link>
            </th>
            {years.map((year) => {
              const fact = values.get(year);
              return (
                <td key={year}>
                  <Value fact={fact} />
                  {currencies.length > 1 && fact?.value != null && (
                    <small>{fact.currency}</small>
                  )}
                </td>
              );
            })}
          </tr>
        ))}
      </YearTable>
    </>
  );
}
