import type { ReactNode } from "react";
import { Link, useParams } from "react-router";
import type { Lineage } from "../api/client";
import { useHistory, useLineage } from "../api/queries";
import { Loaded } from "../components/Status";
import { Value } from "../components/Value";
import { change, coversYear, day, exact, metricLabel, nullReason } from "../lib/format";
import { useTitle } from "../lib/hooks";

export function Fact() {
  const { factId = "" } = useParams();
  const query = useLineage(factId);
  const { company, value } = query.data ?? {};
  const title = value && `${metricLabel(value.metric)}, FY${value.fiscal_year}`;
  useTitle(title && company ? `${company.name}: ${title}` : undefined);
  return <Loaded query={query}>{(lineage) => <Detail lineage={lineage} />}</Loaded>;
}

function Detail({ lineage }: { lineage: Lineage }) {
  const { company, value, filing } = lineage;
  return (
    <>
      <p className="crumb">
        <Link to={`/companies/${company.id}`}>{company.name}</Link>
      </p>
      <h1>
        {metricLabel(value.metric)}, FY{value.fiscal_year}
      </h1>
      <p className="figure">
        {value.value === null
          ? nullReason(value.null_reason).short
          : `${exact(value.value)} ${value.currency ?? ""}`}
      </p>
      <p className="subtitle">
        {period(value)}, from the filing of {day(filing.filed_date)}
      </p>
      <div className="split">
        <section>
          <h2>Where it comes from</h2>
          <Chain lineage={lineage} />
        </section>
        <section>
          <h2>Every reported version</h2>
          <Versions lineage={lineage} />
        </section>
      </div>
    </>
  );
}

/** A missing yearly figure has no start date in the data. */
function period({ metric, period_start, period_end }: Lineage["value"]): string {
  if (period_start) return `${day(period_start)} to ${day(period_end)}`;
  return `${coversYear(metric) ? "Year to" : "At"} ${day(period_end)}`;
}

function Step({ title, children }: { title: string; children: ReactNode }) {
  return (
    <li>
      <h3>{title}</h3>
      {children}
    </li>
  );
}

function Chain({ lineage }: { lineage: Lineage }) {
  const { mapping, fact, filing, file } = lineage;
  return (
    <ol className="chain">
      <Step title="Filing">
        <p>
          {filing.url ? (
            <a href={filing.url} target="_blank" rel="noreferrer">
              {filing.form_type ?? "Filing"}, {day(filing.filed_date)}
            </a>
          ) : (
            `${filing.form_type ?? "Filing"}, ${day(filing.filed_date)}`
          )}
          {filing.is_amendment && " (an amendment)"}
        </p>
        <code>{filing.accession_number}</code>
      </Step>
      {file && (
        <Step title="Downloaded file">
          <p>
            <code>{file.path.split("/").at(-1)}</code>
          </p>
          <details>
            <summary>Path and checksum</summary>
            <code>{file.path}</code>
            {file.sha256 && <code>SHA-256 {file.sha256}</code>}
          </details>
        </Step>
      )}
      {fact && (
        <Step title="Reported concept">
          <code>
            {fact.taxonomy}:{fact.concept}
          </code>
          {fact.dimensions && <code>{fact.dimensions}</code>}
        </Step>
      )}
      {mapping.is_derived ? (
        <Step title="Derived">
          <p>
            Not reported as such. Computed as total liabilities and equity minus total
            equity.
          </p>
          {mapping.derived_from && <code>{mapping.derived_from}</code>}
        </Step>
      ) : mapping.mapping_id ? (
        <Step
          title={`Why it counts as ${metricLabel(lineage.value.metric).toLowerCase()}`}
        >
          {mapping.rationale && <p>{mapping.rationale}</p>}
          <p className="muted">
            {mapping.confidence} confidence, mapping version {mapping.mapping_version}
          </p>
        </Step>
      ) : (
        <Step title="No concept found">
          <p>{nullReason(lineage.value.null_reason).long}</p>
        </Step>
      )}
    </ol>
  );
}

function Versions({ lineage }: { lineage: Lineage }) {
  const { company, value } = lineage;
  const query = useHistory(company.id, {
    metric: value.metric,
    from: value.fiscal_year,
    to: value.fiscal_year,
  });
  return (
    <Loaded query={query}>
      {({ versions }) => {
        let previous: number | null = null;
        const rows = versions.map((version) => {
          const delta =
            version.value_changed && version.value !== null && previous !== null
              ? change(previous, version.value)
              : null;
          previous = version.value ?? previous;
          return { version, delta };
        });
        return (
          <div className="table-scroll">
            <table className="numbers">
              <thead>
                <tr>
                  <th scope="col">Filed</th>
                  <th scope="col" className="text">
                    Form
                  </th>
                  <th scope="col">Value</th>
                  <th scope="col">Change</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(({ version, delta }) => (
                  <tr
                    key={version.fact_id}
                    aria-current={version.fact_id === lineage.fact_id || undefined}
                  >
                    <th scope="row">{day(version.filed_date)}</th>
                    <td className="text">
                      {version.form_type}
                      {!version.is_own_year && <small>as a comparative</small>}
                    </td>
                    <td>
                      <Value fact={version} />
                    </td>
                    <td>{delta ?? <span className="muted">–</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      }}
    </Loaded>
  );
}
