# ADR 23: The US universe is the S&P 500, downloaded in batches

**Status:** Accepted
**Date:** 2026-12-17

## Context

Each of the first 50 companies was entered and checked by hand in
`config/universe.toml`. For 500 that is too slow. What a US entry needs is a CIK, a
ticker, a display name, and how the company names its fiscal years (ADR 17). Company
Facts is about 5 MB per company, so a run over all 500 downloads about 2.5 GB, even
when nothing has changed.

## Options

Where the list comes from:

| | Wikipedia's list as a CSV | The SEC's company_tickers.json | An index provider |
|---|---|---|---|
| Says who is in the index | Yes | No | Yes |
| Has the CIK | Yes | Yes | No |
| Free to reuse | Yes, with credit (CC BY-SA 4.0) | Yes | No |

How fiscal years are named: ask EDGAR, which is sometimes wrong, or check each company
by hand.

Where the entries go: in the same file, or in a generated one beside it.

## Decision

- `make universe` adds the members that `config/universe.toml` lacks, at its end, and
  writes the dbt seed. It never changes or removes an entry: a company that leaves the
  index stays, and an entry can be corrected by hand.
- One small SEC request per company (every value of its total assets) gives the year
  each 10-K states for itself. The last three must agree on the naming, leaving out a
  year that fits neither way. This is stricter than Gold's check, which compares only
  the latest 10-K.
- A company is left out, and reported, when its 10-Ks disagree, when it has no recent
  10-K in US dollars, or when its ticker is already there under another CIK.
- `xbrl-ingest edgar --limit N` (`make ingest LIMIT=N`) takes the companies that have
  waited longest: those never downloaded, then the oldest downloads. The same command,
  repeated, first adds every company and then keeps them fresh. The manifests say what
  was downloaded, so there is no cursor to keep.

## Consequences

- On 2026-12-17: 500 companies in the list, 28 of them in the universe already, 466
  added. CrowdStrike, Kroger and Salesforce state years that disagree; they were
  entered by hand from the text of their 10-Ks.
- Left out: Honeywell Aerospace and Vylor, which have no 10-K yet, and Exxon Mobil's new
  holding company. Exxon's history is under its old CIK, which the universe keeps. Its
  next 10-K will be under the new one, and nothing joins the two yet.
- A company that always states the wrong year would be named wrongly, and Gold's check
  would agree with it.
- The added entries have no `cases` or `note`: nobody has looked at how they report.
  `rpt_mapping_coverage` shows what the mapping does not find.
- European companies are still added by hand (ADR 13).
