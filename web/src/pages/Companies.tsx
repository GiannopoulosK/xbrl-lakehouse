import { Link } from "react-router";
import { useCompanies } from "../api/queries";
import { Segmented } from "../components/Controls";
import { Intro } from "../components/Intro";
import { Loaded } from "../components/Status";
import { country } from "../lib/format";
import { useFilters, useTitle } from "../lib/hooks";

const MONTH = new Intl.DateTimeFormat("en", { month: "long", timeZone: "UTC" });
const yearEnd = (mmdd: string | null) =>
  mmdd ? MONTH.format(new Date(Date.UTC(2000, Number(mmdd.slice(0, 2)) - 1, 1))) : "–";

export function Companies() {
  useTitle(undefined);
  const query = useCompanies();
  const [params, set] = useFilters();
  const search = params.get("q") ?? "";
  const region = params.get("region") ?? "";

  return (
    <>
      <Intro companies={query.data} />
      <h2 className="section-title">Companies</h2>
      <div className="filters">
        <label className="field">
          Search
          <input
            type="search"
            placeholder="Name, ticker or country"
            value={search}
            onChange={(event) => set({ q: event.target.value })}
          />
        </label>
        <Segmented
          label="Filed with"
          value={region}
          options={[
            ["", "All"],
            ["us-gaap", "SEC (US GAAP)"],
            ["ifrs-full", "ESEF (IFRS)"],
          ]}
          onChange={(value) => set({ region: value })}
        />
      </div>
      <Loaded query={query}>
        {(companies) => {
          const wanted = search.trim().toLowerCase();
          const found = companies.filter(
            (c) =>
              (!region || c.reporting_standard === region) &&
              `${c.name} ${c.ticker ?? ""} ${country(c.country)}`
                .toLowerCase()
                .includes(wanted),
          );
          if (found.length === 0)
            return (
              <p className="status">
                No company matches.
                <button type="button" onClick={() => set({ q: null, region: null })}>
                  Clear the filters
                </button>
              </p>
            );
          return (
            <div className="table-scroll">
              <table>
                <caption>
                  {found.length} of {companies.length} companies
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Company</th>
                    <th scope="col">Ticker</th>
                    <th scope="col">Country</th>
                    <th scope="col">Year ends in</th>
                    <th scope="col">Industry</th>
                  </tr>
                </thead>
                <tbody>
                  {found.map((c) => (
                    <tr key={c.id}>
                      <th scope="row">
                        <Link to={`/companies/${c.id}`}>{c.name}</Link>
                      </th>
                      <td>{c.ticker ?? "–"}</td>
                      <td>{country(c.country)}</td>
                      <td>{yearEnd(c.fiscal_year_end)}</td>
                      <td className="muted">{c.industry ?? "–"}</td>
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
