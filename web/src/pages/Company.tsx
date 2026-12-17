import { Link, NavLink, useParams } from "react-router";
import type { Currency, Financials } from "../api/client";
import { useCompanies, useFinancials, useMetrics } from "../api/queries";
import { BarChart } from "../components/BarChart";
import { Segmented, YearsControl } from "../components/Controls";
import { Loaded } from "../components/Status";
import { YearTable } from "../components/YearTable";
import { Value } from "../components/Value";
import { CORE_METRICS, country, day, metricLabel } from "../lib/format";
import { firstYear, useFilters, useTitle } from "../lib/hooks";
import { yearSpan } from "../lib/scale";
import { Revisions } from "./Revisions";

export function CompanyPage({ view }: { view: "financials" | "revisions" }) {
  const { id = "" } = useParams();
  const companies = useCompanies().data;
  const company = companies?.find((c) => c.id === id);
  useTitle(company?.name);
  if (companies && !company)
    return (
      <p className="status">
        No company has this ID. <Link to="/">See the companies</Link>
      </p>
    );
  return (
    <>
      <h1>{company?.name ?? " "}</h1>
      <p className="subtitle">
        {company &&
          [
            company.ticker,
            country(company.country),
            company.reporting_standard === "us-gaap" ? "US GAAP" : "IFRS",
            company.industry,
          ]
            .filter(Boolean)
            .join(" · ")}
      </p>
      <nav className="tabs" aria-label="Company">
        <NavLink to={`/companies/${id}`} end>
          Financials
        </NavLink>
        <NavLink to={`/companies/${id}/revisions`}>Revisions</NavLink>
        <Link to={`/compare?company=${id}`}>Compare with others</Link>
      </nav>
      {view === "financials" ? <FinancialsView id={id} /> : <Revisions id={id} />}
    </>
  );
}

function FinancialsView({ id }: { id: string }) {
  const [params, set] = useFilters();
  const currency: Currency = params.get("currency") === "EUR" ? "EUR" : "reporting";
  const asOf = params.get("as_of");
  const query = useFinancials(id, { from: firstYear(params), as_of: asOf, currency });
  return (
    <>
      <div className="filters">
        <YearsControl
          value={params.get("years")}
          onChange={(years) => set({ years })}
        />
        <Segmented
          label="Currency"
          value={currency}
          options={[
            ["reporting", "As reported"],
            ["EUR", "EUR"],
          ]}
          onChange={(value) => set({ currency: value === "EUR" ? value : null })}
        />
        <label className="field">
          As known on
          <input
            type="date"
            value={asOf ?? ""}
            max={new Date().toISOString().slice(0, 10)}
            onChange={(event) => set({ as_of: event.target.value })}
          />
        </label>
        {asOf && (
          <button type="button" onClick={() => set({ as_of: null })}>
            Back to the latest
          </button>
        )}
      </div>
      {asOf && (
        <p className="note">
          Only what filings had made public by {day(asOf)}. Later filings and amendments
          are left out.
        </p>
      )}
      <Loaded query={query}>{(data) => <Figures data={data} />}</Loaded>
    </>
  );
}

function Figures({ data }: { data: Financials }) {
  const definitions = new Map(useMetrics().data?.map((m) => [m.metric, m.definition]));
  if (data.values.length === 0)
    return <p className="status">No annual figures for these filters.</p>;
  const years = yearSpan(data.values.map((v) => v.fiscal_year));
  const currencies = [...new Set(data.values.flatMap((v) => v.currency ?? []))];
  const rows = CORE_METRICS.map((metric) => ({
    metric,
    values: new Map(
      data.values.filter((v) => v.metric === metric).map((v) => [v.fiscal_year, v]),
    ),
  }));
  return (
    <>
      <div className="cards">
        {rows.map(({ metric, values }) => (
          <section className="card" key={metric}>
            <h2>{metricLabel(metric)}</h2>
            <BarChart label={metricLabel(metric)} years={years} values={values} />
          </section>
        ))}
      </div>
      <YearTable
        years={years}
        corner="Metric"
        className="numbers"
        caption={
          <>
            {currencies.join(", ")}, by fiscal year. <sup className="revised">R</sup>{" "}
            marks a figure revised since it was first reported.
          </>
        }
      >
        {rows.map(({ metric, values }) => (
          <tr key={metric}>
            <th scope="row" title={definitions.get(metric)}>
              {metricLabel(metric)}
            </th>
            {years.map((year) => (
              <td key={year}>
                <Value fact={values.get(year)} />
              </td>
            ))}
          </tr>
        ))}
      </YearTable>
    </>
  );
}
