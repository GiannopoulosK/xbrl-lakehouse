import { Link } from "react-router";
import type { CoverageCell } from "../api/client";
import { useCompanies, useCoverage } from "../api/queries";
import { YearsControl } from "../components/Controls";
import { Loaded } from "../components/Status";
import { YearTable } from "../components/YearTable";
import { CORE_METRICS, metricLabel, nullReason } from "../lib/format";
import { firstYear, useFilters, useTitle } from "../lib/hooks";
import { yearSpan } from "../lib/scale";

const has = (cell: CoverageCell) => cell.status !== "null";

/** "Cash: not reported, filled by a later filing" */
function describe(cell: CoverageCell): string {
  const name = metricLabel(cell.metric);
  if (cell.status === "derived") return `${name}: derived from other figures`;
  if (cell.status === "reported") return `${name}: reported as ${cell.concept ?? "?"}`;
  const reason = nullReason(cell.null_reason).short.toLowerCase();
  return `${name}: ${reason}${cell.filled_later ? ", filled by a later filing" : ""}`;
}

export function Coverage() {
  useTitle("Coverage");
  const [params, set] = useFilters();
  const query = useCoverage({ from: firstYear(params) });
  const companies = useCompanies();
  const metric = CORE_METRICS.find((m) => m === params.get("metric"));
  return (
    <>
      <h1>Coverage</h1>
      <p className="subtitle">
        How many of the six core metrics each year’s own annual report gave.
      </p>
      <div className="filters">
        <YearsControl
          value={params.get("years")}
          onChange={(years) => set({ years })}
        />
        <label className="field">
          Metric
          <select
            value={metric ?? ""}
            onChange={(event) => set({ metric: event.target.value })}
          >
            <option value="">All six</option>
            {CORE_METRICS.map((m) => (
              <option key={m} value={m}>
                {metricLabel(m)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <Loaded query={query}>
        {(all) => {
          const cells = metric ? all.filter((c) => c.metric === metric) : all;
          const years = yearSpan(cells.map((c) => c.fiscal_year));
          const groups = Map.groupBy(cells, (c) => `${c.company_id}|${c.fiscal_year}`);
          const missing = cells.filter((c) => !has(c));
          const name = (id: string) =>
            companies.data?.find((c) => c.id === id)?.name ?? id;
          const ids = [...new Set(cells.map((c) => c.company_id))].sort((a, b) =>
            name(a).localeCompare(name(b)),
          );
          return (
            <>
              <dl className="stats">
                <div>
                  <dt>Figures found</dt>
                  <dd>{((1 - missing.length / cells.length) * 100).toFixed(1)}%</dd>
                </div>
                <div>
                  <dt>Missing</dt>
                  <dd>{missing.length.toLocaleString("en-US")}</dd>
                </div>
                <div>
                  <dt>Filled by a later filing</dt>
                  <dd>{missing.filter((c) => c.filled_later).length}</dd>
                </div>
              </dl>
              <YearTable
                years={years}
                corner="Company"
                className="matrix"
                caption={
                  <>
                    {metric ? metricLabel(metric) : "Core metrics found"} by company and
                    fiscal year. A dash is a year without an annual report in the data.
                  </>
                }
              >
                {ids.map((id) => (
                  <tr key={id}>
                    <th scope="row">
                      <Link to={`/companies/${id}`}>{name(id)}</Link>
                    </th>
                    {years.map((year) => (
                      <Cell key={year} cells={groups.get(`${id}|${year}`)} />
                    ))}
                  </tr>
                ))}
              </YearTable>
              <Missing cells={missing} name={name} />
            </>
          );
        }}
      </Loaded>
    </>
  );
}

function Cell({ cells }: { cells: CoverageCell[] | undefined }) {
  if (!cells) return <td className="muted">–</td>;
  const found = cells.filter(has).length;
  const full = found === cells.length;
  const only = cells.length === 1 ? cells[0] : undefined;
  return (
    <td
      className={full ? "cell-full" : found === 0 ? "cell-none" : "cell-part"}
      title={cells
        .filter((c) => only || !has(c))
        .map(describe)
        .join("\n")}
    >
      {only
        ? { reported: "Reported", derived: "Derived", null: "Missing" }[only.status]
        : `${found}/${cells.length}`}
    </td>
  );
}

/** The gaps, company by company: what the matrix shows on hover, as text. */
function Missing({
  cells,
  name,
}: {
  cells: CoverageCell[];
  name: (id: string) => string;
}) {
  if (cells.length === 0) return null;
  const groups = [...Map.groupBy(cells, (c) => `${c.company_id}|${c.metric}`).values()];
  return (
    <div className="table-scroll">
      <table>
        <caption>What is missing, and why</caption>
        <thead>
          <tr>
            <th scope="col">Company</th>
            <th scope="col">Metric</th>
            <th scope="col">Reason</th>
            <th scope="col">Fiscal years</th>
          </tr>
        </thead>
        <tbody>
          {groups
            .flatMap((group) => (group[0] ? [{ first: group[0], group }] : []))
            .sort((a, b) =>
              name(a.first.company_id).localeCompare(name(b.first.company_id)),
            )
            .map(({ first, group }) => (
              <tr key={`${first.company_id}|${first.metric}`}>
                <th scope="row">
                  <Link to={`/companies/${first.company_id}`}>
                    {name(first.company_id)}
                  </Link>
                </th>
                <td>{metricLabel(first.metric)}</td>
                <td>
                  {[...new Set(group.map((c) => nullReason(c.null_reason).short))].join(
                    ", ",
                  )}
                </td>
                <td>
                  {group
                    .map(
                      (c) =>
                        `${c.fiscal_year}${c.filled_later ? " (filled later)" : ""}`,
                    )
                    .join(", ")}
                </td>
              </tr>
            ))}
        </tbody>
      </table>
    </div>
  );
}
