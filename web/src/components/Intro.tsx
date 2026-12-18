import { Link } from "react-router";
import type { Company } from "../api/client";

export const REPOSITORY = "https://github.com/GiannopoulosK/xbrl-lakehouse";

const GOPRO = "0001500435";
/** GoPro's FY2025 net income from its 10-K/A. The ID is a hash of the value's keys,
 * so it stays the same across rebuilds. */
const GOPRO_NET_INCOME =
  "5a8b6cd0ac2962aa042cb1b59bbfd8aa244180049fdaa22516ea9e72eb65cfcf";
const COMPARED = [
  "0000320193", // Apple
  "0000789019", // Microsoft
  "549300DAQ1CVT6CXN342", // Novo Nordisk
  "724500Y6DUVHQD6OXN27", // ASML
];

const TOUR = [
  {
    title: "A revised figure",
    text: "GoPro amended its FY2025 10-K. Both versions stay, with the filing that changed each.",
    to: `/companies/${GOPRO}/revisions`,
  },
  {
    title: "US and EU, in euros",
    text: "Apple and Microsoft beside Novo Nordisk and ASML: US GAAP and IFRS at ECB rates.",
    to: `/compare?${COMPARED.map((id) => `company=${id}`).join("&")}`,
  },
  {
    title: "Back to the source",
    text: "One figure traced to its concept, the mapping that chose it, the filing and the downloaded file.",
    to: `/facts/${GOPRO_NET_INCOME}`,
  },
  {
    title: "What is missing, and why",
    text: "Which figures each annual report gave, and the reason for every gap.",
    to: "/coverage",
  },
];

/** What the site is, and where to start: the top of the home page. */
export function Intro({ companies }: { companies: readonly Company[] | undefined }) {
  const us = companies?.filter((c) => c.reporting_standard === "us-gaap").length;
  const eu = companies && us !== undefined ? companies.length - us : undefined;
  return (
    <section className="intro" aria-labelledby="intro-title">
      <h1 id="intro-title">Company financials, as filed</h1>
      <p className="lede">
        Revenue, profit, assets and cash of{" "}
        {companies ? `${us} US and ${eu} EU companies` : "US and EU companies"}, read
        from the XBRL in their annual reports. Each figure keeps every version a filing
        reported, and leads back to the filing it came from.{" "}
        <a href={REPOSITORY}>How it is built</a>
      </p>
      <ul className="tour">
        {TOUR.map((item) => (
          <li key={item.to}>
            <h2>
              <Link to={item.to}>{item.title}</Link>
            </h2>
            <p>{item.text}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
