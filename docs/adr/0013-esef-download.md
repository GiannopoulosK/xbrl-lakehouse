# ADR 13: Downloading ESEF annual reports from filings.xbrl.org

**Status:** Accepted
**Date:** 2026-12-16

## Context

The validation slice has five EU companies (TotalEnergies, Novo Nordisk, Heineken,
KONE, Carlsberg) that file ESEF reports. filings.xbrl.org, run by XBRL
International, collects ESEF filings and processes each into an xBRL-JSON report.
A check of the five companies' FY2024 and FY2025 filings found:

- The site has a JSON:API (`/api/filings`, `/api/entities`) and a static index file
  per year of period end, `/indexes/filings-{year}.json` (about 4 MB, 2,825 filings
  for 2025), with every filing and its entity's LEI. A year with no filings answers
  404. The index files and reports answer a conditional request with 304.
- Each filing has a report package (10 to 25 MB, the iXBRL report and its taxonomy
  extension) and an xBRL-JSON report: every fact with its concept, period, unit,
  decimals and dimensions. A report holds 300 to 650 numeric facts; its size is
  mostly text blocks: 0.1 to 1.4 MB for KONE and Novo Nordisk, 5 to 8 MB for
  Heineken and Carlsberg, 20 to 31 MB for TotalEnergies. Reports for 2020 and 2021
  are small, before text blocks had to be tagged.
- A report can be filed more than once for the same period: in more than one
  language (KONE files an English and a Finnish copy) or in more than one country
  (TotalEnergies' English copy is filed under GB, its French one under FR). The
  filing ID (`fxo_id`: LEI, period end, `ESEF`, country, copy number) does not say
  the language; the report's text facts do.
- Novo Nordisk and Carlsberg also file interim reports, under other period ends.
- The site asks callers for a User-Agent with a contact email. It publishes no rate
  limit.

## Options

What to download:

| | xBRL-JSON only | Report packages too |
|---|---|---|
| Size per report | About 1.5 MB | 10 to 25 MB more |
| Facts for Silver | All of them, already parsed | The same, after an iXBRL parse |
| Labels and calculations of extension concepts | No | Yes |

Where to choose one copy of a report:

| | In the downloader | In Silver |
|---|---|---|
| Landed files | One per company and period | Every copy |
| Silver | One filing per report, like EDGAR | Must rank copies of the same facts |
| Changing the choice | A new run with the rule changed | A rebuild |

How to find the filings: the API (one request per company and filter) or the
yearly index files (one request per year, conditional).

## Decision

- **Index files.** The downloader asks for each yearly index file from 2020, the
  first ESEF year, to the run's year. One requested before is asked for with
  `If-Modified-Since`; on 304 its last upload is read back from the volume. A 404
  is a year with no filings yet. Each changed index file lands as
  `esef/{date}/{run}/index_filings-{year}.json`, dataset `index`, entity `all`.
- **Annual reports only.** A company's filings are those whose period ends on its
  `fiscal_year_end` (MM-DD, in `config/universe.toml`), which drops interim reports.
  A filing without an xBRL-JSON report (the site could not process it) is ignored.
- **One copy per company and period, chosen in the downloader.** Every copy is
  downloaded (conditionally). The copy kept in an earlier run stays kept, even if
  it failed this time, so the kept filing never switches by accident. Otherwise the
  first copy by: English (the most common `language` of its text facts), has a
  publication date, fewest validation errors, lowest filing ID. A warning is logged
  when no copy is English. The kept copy lands as
  `esef/{date}/{run}/xbrl_json_{filing_id}.json`, dataset `xbrl_json`, entity the
  LEI. The other copies are recorded with a new manifest status, `skipped`, with
  their hash and Last-Modified but no path, so later runs ask for them only if
  they changed.
- **Bronze.** Two streams like the EDGAR ones (ADR 5), one row per file, kept
  whole: `bronze.esef_index` and `bronze.esef_xbrl_json`, with the same columns.
  `entity_id` is the LEI at the start of the filing ID, or `all` for an index
  file. The landed-file quality rules cover both.
- **xBRL-JSON only.** Report packages wait for Phase 4 (iXBRL lineage), which needs
  them.
- **Client.** `integrations/xbrl_filings/` follows the SEC layout and uses the
  same rate-limited, retrying HTTP layer, now shared as
  `integrations/http_adapter.py`. At most 2 requests a second by default. The
  User-Agent is `XBRL_FILINGS_USER_AGENT`, or `SEC_USER_AGENT` when that is unset.
- **CLI.** `xbrl-ingest esef [--lei ...]`, with the same storage options, manifest
  and exit statuses as `xbrl-ingest edgar`. `make ingest` runs both.

## Consequences

- A first run downloads about 25 MB of index files and three to four reports per
  company and year; a later run downloads only what changed.
- The filing ID stands in for EDGAR's accession number, and the LEI for the CIK.
- A company whose financial year end changes needs its `fiscal_year_end` updated,
  or the transition year's report is missed; the coverage report shows the gap.
- The choice sticks: a changed rule applies only to reports not yet kept. If a
  wrong copy was kept, switching it needs a per-company override, not built yet.
  The filing ID reaches Gold provenance, so a wrong copy is visible there.
