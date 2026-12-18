import { useEffect } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router";
import { REPOSITORY } from "./components/Intro";
import { Companies } from "./pages/Companies";
import { CompanyPage } from "./pages/Company";
import { Compare } from "./pages/Compare";
import { Coverage } from "./pages/Coverage";
import { Fact } from "./pages/Fact";

function NotFound() {
  return (
    <p className="status">
      No such page. <Link to="/">See the companies</Link>
    </p>
  );
}

export function App() {
  const { pathname } = useLocation();
  useEffect(() => {
    // In braces: newer browsers return a promise here, which is not a clean-up.
    window.scrollTo(0, 0);
  }, [pathname]);
  return (
    <>
      <header className="top">
        <Link className="brand" to="/">
          XBRL lakehouse
        </Link>
        <nav aria-label="Main">
          <NavLink to="/" end>
            Companies
          </NavLink>
          <NavLink to="/compare">Compare</NavLink>
          <NavLink to="/coverage">Coverage</NavLink>
        </nav>
        <a className="repository" href={REPOSITORY}>
          GitHub
        </a>
      </header>
      <main>
        <Routes>
          <Route index element={<Companies />} />
          <Route path="companies/:id" element={<CompanyPage view="financials" />} />
          <Route
            path="companies/:id/revisions"
            element={<CompanyPage view="revisions" />}
          />
          <Route path="compare" element={<Compare />} />
          <Route path="coverage" element={<Coverage />} />
          <Route path="facts/:factId" element={<Fact />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
      <footer>
        Figures from SEC EDGAR and ESEF filings, with ECB euro reference rates. Open any
        figure to see the filing it comes from.{" "}
        <a href={REPOSITORY}>Source on GitHub</a>
      </footer>
    </>
  );
}
