import { useHistory } from "../api/queries";
import { YearsControl } from "../components/Controls";
import { Loaded } from "../components/Status";
import { Value } from "../components/Value";
import { change, day, metricLabel } from "../lib/format";
import { firstYear, useFilters } from "../lib/hooks";
import { revisions } from "../lib/revisions";

export function Revisions({ id }: { id: string }) {
  const [params, set] = useFilters();
  const query = useHistory(id, { from: firstYear(params) });
  return (
    <>
      <div className="filters">
        <YearsControl
          value={params.get("years")}
          onChange={(years) => set({ years })}
        />
      </div>
      <Loaded query={query}>
        {({ versions }) => {
          const found = revisions(versions);
          if (found.length === 0)
            return (
              <p className="status">
                No figure in these years changed after it was first reported.
              </p>
            );
          return (
            <div className="table-scroll">
              <table className="numbers">
                <caption>
                  {found.length} {found.length === 1 ? "figure" : "figures"} changed
                  after the first report, the most recent change first
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Figure</th>
                    <th scope="col">First reported</th>
                    <th scope="col">Now</th>
                    <th scope="col">Change</th>
                    <th scope="col" className="text">
                      Changed by
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {found.map(({ key, original, changes, latest }) => (
                    <tr key={key}>
                      <th scope="row">
                        {metricLabel(original.metric)}, FY{original.fiscal_year}
                      </th>
                      <td>
                        <Value fact={original} />
                        <small>{day(original.filed_date)}</small>
                      </td>
                      <td>
                        <Value fact={latest} />
                        <small>{latest.currency}</small>
                      </td>
                      <td>{change(original.value ?? 0, latest.value ?? 0) ?? "–"}</td>
                      <td className="text">
                        {changes.map((v) => (
                          <div key={v.fact_id}>
                            {v.form_type ?? "Filing"} of {day(v.filed_date)}
                            {v.is_amendment ? ", an amendment" : ""}
                          </div>
                        ))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }}
      </Loaded>
    </>
  );
}
