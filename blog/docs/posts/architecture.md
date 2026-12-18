---
date: 2026-12-18
authors: [konstantinos]
categories: [Architecture]
slug: architecture
---

# How the XBRL lakehouse fits together

Listed companies publish their financial statements in XBRL: every figure in the
report is tagged with a concept from a taxonomy, a period and a unit. That makes
them machine-readable, but not comparable. Two companies can tag revenue with
different concepts, one company can change its concept from one year to the next, and
every annual report restates figures from earlier years. This project turns those
filings into a small set of comparable figures, keeps every version of each, and
leads every figure back to the filing it came from. It runs on free plans only.

This post walks through the parts, from download to the public site, and why each
sits where it does.

<!-- more -->

## The flow

```mermaid
flowchart TB
    subgraph sources[Public sources]
        direction TB
        sec[SEC EDGAR<br/>Company Facts, submissions,<br/>Financial Statement Data Sets]
        esef[filings.xbrl.org<br/>ESEF annual reports]
        ecb[ECB<br/>euro reference rates]
    end
    dl[Downloader, a Python CLI]
    subgraph dbx[Databricks Free Edition]
        direction LR
        landing[(Landing volume<br/>raw files, manifests)]
        bronze[Bronze<br/>whole files, hashed]
        silver[Silver<br/>facts, filings, metric values,<br/>quarantine]
        gold[Gold<br/>star schema, built by dbt]
        landing --> bronze --> silver --> gold
    end
    subgraph hosting[Public site, free plans]
        direction LR
        pg[(Postgres on Neon<br/>copy of Gold)]
        site[FastAPI and React<br/>on Render]
        pg --> site
    end
    sources --> dl --> dbx
    dbx -- make sync --> hosting
```

## Sources

- **SEC EDGAR.** For each US company, *Company Facts* is one JSON document with every
  value the company has ever tagged, each with the filing that reported it. The
  *submissions* documents list the filings themselves: form, dates, report period.
  Company Facts leaves out values tagged with dimensions, so a few companies whose
  revenue line only exists as a dimension member also need the SEC's quarterly
  *Financial Statement Data Sets*.
- **filings.xbrl.org.** EU companies publish annual reports in the ESEF format, and
  this index collects them as xBRL-JSON.
- **The ECB.** Daily euro reference rates, to compare US and EU companies in one
  currency.

## Download, outside Databricks

The downloader is a Python CLI that runs on a laptop, not a Databricks job. Free
Edition documents outbound internet access as limited to trusted domains. Both
sources were reachable when I tested it, but that is observed, not promised.
Rate-limited downloading is also mostly waiting, and waiting on serverless compute
spends the daily quota.

Each run writes a manifest: one JSON line per file it tried, with the source URL, the
SHA-256, and whether it was uploaded, unchanged, skipped or failed. A file is uploaded
only when its hash differs from the last upload from the same URL, so a daily run
lands only what changed. A failed download is recorded too, so a missing company
shows up in a table, not only in a log.

## Bronze: whole files, never parsed

Auto Loader streams the landed files into Bronze tables, one row per file: the
content, its hash, its size and where it came from. Nothing is parsed. Bronze is the
record of what was downloaded, and everything after it can be rebuilt from it.

Nothing in a file can stop the load. A file that is not valid UTF-8 keeps its hash
with a null content, and a file the manifest doesn't list is loaded anyway and
reported by a quality rule. A file that failed the load would be retried on every
run and block every file behind it.

## Silver: parse, merge, map, quarantine

Silver is PySpark. Each Bronze stream is read with `availableNow` and merged into its
Silver tables batch by batch. The merge inserts new keys, and updates a row only
when the source file is newer *and* a value differs. Replaying a batch, or loading
an unchanged copy of a file, therefore changes nothing. 14,818 filings give
3.5 million facts.

Then the mapping chooses one value per company, metric, fiscal year and filing. The
mapping is a versioned table of concepts per metric, with a priority, a confidence
and a written reason. Company-specific rows replace the global ones where a filer's
tags mean something else. Before that, hard quality rules quarantine candidate
facts that can't be right: a period that ends before it starts, a total equity
smaller than the parent's share of it, zero total assets. Each
quarantined fact keeps the rule and the reason. When no concept is found, the result
is an explicit null with a reason, not a missing row.

## Gold: dbt on the SQL warehouse

dbt builds Gold on the SQL warehouse: a star schema around a fact table that keeps
every reported version of every figure. The next post covers the model. Every Gold
column has a type in an enforced contract, so a model that drifts fails the build.
Unit tests cover the tricky rules, and data tests check the numbers against each
other. A failed error-level test fails the job.

## One job, deployed from code

A Databricks Asset Bundle defines the schemas, volumes and the job. The same code
deploys to a personal dev target and a demo target. The job runs Bronze, the Silver
streams, the metric resolution and dbt in order, in about eight minutes for 150
companies. GitHub Actions runs the checks on every pull request, and again before it
deploys each push to `main`.

## Serving: a copy of Gold, not the warehouse

The site could query the warehouse directly, and locally it does. In public it would
spend the free compute quota on visitors, and the warehouse takes seconds to wake
up. Gold is small, about 45,000 figure versions, and changes only when the pipeline
runs. So `make sync` copies the tables the API reads into Postgres on Neon's free
plan. It builds the new copy beside the old one and swaps them in one transaction,
so the site never sees half a sync. One Docker image on Render's free plan serves
the FastAPI app and the React site.

## Where it departs from the textbook

- **Bronze keeps files, not rows.** Many medallion examples parse JSON into columns
  in Bronze. Here Bronze is the file as downloaded, with its hash, and parsing
  belongs to Silver. Rebuilding Silver never needs another download.
- **Ingestion runs outside the platform.** On a paid workspace the downloader could
  be a job. On a free one it depends on what the platform promises, and the
  manifest makes the hand-over explicit either way.
- **The public site doesn't read the lakehouse.** Gold is the source of truth, and
  Postgres is a read-only copy that the API's queries treat the same way: the API's
  tests run every query on both engines.
- **Bad data is kept and labelled, not dropped.** Silver quarantines with a reason,
  and Gold stores nulls with a reason. A coverage report shows which figures each
  annual report gave.

The next post is about the data model: one fact table with a row per filing, and
three ways to read it.
