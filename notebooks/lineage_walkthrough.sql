-- Databricks notebook source
-- MAGIC %md
-- MAGIC # Lineage walkthrough: one Gold value back to its filing
-- MAGIC
-- MAGIC Every Gold row carries its provenance. This notebook follows one value back,
-- MAGIC layer by layer:
-- MAGIC
-- MAGIC 1. `gold.fct_financials`: the latest value, with the original next to it
-- MAGIC 2. `gold.fct_financials_history`: every filing's version of it
-- MAGIC 3. `silver.metric_values` and `silver.metric_mapping`: the mapping row that chose the concept
-- MAGIC 4. `silver.facts`: the reported fact
-- MAGIC 5. `bronze.edgar_companyfacts` and `ops.ingest_manifest`: the landed file, its hash and source URL
-- MAGIC 6. The filing on EDGAR
-- MAGIC
-- MAGIC Set the widgets, then run all. `schema_prefix` is `dev_<user>_` for the dev
-- MAGIC target and empty for demo.

-- COMMAND ----------

CREATE WIDGET TEXT schema_prefix DEFAULT 'dev_<user>_';
CREATE WIDGET TEXT entity_id DEFAULT '0001500435';
CREATE WIDGET TEXT metric DEFAULT 'net_income';
CREATE WIDGET TEXT fiscal_year DEFAULT '2025';

-- COMMAND ----------

-- MAGIC %md ## 1. The latest value (Gold)

-- COMMAND ----------

SELECT c.name, f.metric, f.fiscal_year_label, f.value, f.currency, f.form_type, f.filed_date,
       f.version_count, f.original_value, f.is_revised, f.history_key
FROM IDENTIFIER('xbrl_lakehouse.' || :schema_prefix || 'gold.fct_financials') AS f
JOIN IDENTIFIER('xbrl_lakehouse.' || :schema_prefix || 'gold.dim_company') AS c USING (entity_id)
WHERE f.entity_id = :entity_id AND f.metric = :metric AND f.fiscal_year_label = :fiscal_year

-- COMMAND ----------

-- MAGIC %md ## 2. Every filing's version (Gold history)

-- COMMAND ----------

SELECT version_seq, filed_date, form_type, accession_number, is_primary_period,
       value, value_changed, null_reason, mapping_id, filing_url
FROM IDENTIFIER('xbrl_lakehouse.' || :schema_prefix || 'gold.fct_financials_history')
WHERE entity_id = :entity_id AND metric = :metric AND fiscal_year_label = :fiscal_year
ORDER BY version_seq

-- COMMAND ----------

-- MAGIC %md ## 3. The mapping row behind each version (Silver)

-- COMMAND ----------

SELECT h.version_seq, h.accession_number, m.mapping_id, m.concept, m.priority,
       m.mapping_confidence, m.mapping_rationale, h.mapping_version
FROM IDENTIFIER('xbrl_lakehouse.' || :schema_prefix || 'gold.fct_financials_history') AS h
LEFT JOIN IDENTIFIER('xbrl_lakehouse.' || :schema_prefix || 'silver.metric_mapping') AS m
  ON m.mapping_id = h.mapping_id AND m.mapping_version = h.mapping_version
WHERE h.entity_id = :entity_id AND h.metric = :metric AND h.fiscal_year_label = :fiscal_year
ORDER BY h.version_seq

-- COMMAND ----------

-- MAGIC %md ## 4. The reported facts (Silver)

-- COMMAND ----------

SELECT h.version_seq, f.taxonomy, f.concept, f.concept_label, f.period_start, f.period_end,
       f.value, f.unit, f.form_type, f.filed_date, f.fiscal_year AS edgar_fy, f.frame,
       f.fact_key, f.source_file_path
FROM IDENTIFIER('xbrl_lakehouse.' || :schema_prefix || 'gold.fct_financials_history') AS h
JOIN IDENTIFIER('xbrl_lakehouse.' || :schema_prefix || 'silver.facts') AS f
  ON f.fact_key = h.fact_key AND f.pipeline_version = h.pipeline_version
WHERE h.entity_id = :entity_id AND h.metric = :metric AND h.fiscal_year_label = :fiscal_year
ORDER BY h.version_seq

-- COMMAND ----------

-- MAGIC %md ## 5. The landed file and where it came from (Bronze, ops)

-- COMMAND ----------

SELECT DISTINCT h.source_file_uri, b.sha256, b.size_bytes, b.ingest_run_id, b.loaded_at,
       m.source_url, m.fetched_at, m.sha256 = b.sha256 AS hash_matches_manifest
FROM IDENTIFIER('xbrl_lakehouse.' || :schema_prefix || 'gold.fct_financials_history') AS h
JOIN IDENTIFIER('xbrl_lakehouse.' || :schema_prefix || 'bronze.edgar_companyfacts') AS b
  ON b.file_path = h.source_file_uri
LEFT JOIN IDENTIFIER('xbrl_lakehouse.' || :schema_prefix || 'ops.ingest_manifest') AS m
  ON m.path = b.file_path
WHERE h.entity_id = :entity_id AND h.metric = :metric AND h.fiscal_year_label = :fiscal_year

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## 6. The filing
-- MAGIC
-- MAGIC `filing_url` in step 2 opens the filing's index page on EDGAR, where the
-- MAGIC statement shows the same figure.
-- MAGIC
-- MAGIC Unity Catalog's lineage graph shows the same chain at table level: open
-- MAGIC `fct_financials_history` in Catalog Explorer, then the Lineage tab.
