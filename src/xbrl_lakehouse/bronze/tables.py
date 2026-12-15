from xbrl_lakehouse.common.tables import TableDefinition

# One per Bronze stream, named like the stream and its table. Bronze only appends,
# so there are no merge keys.
EDGAR_COMPANYFACTS = TableDefinition("xbrl_lakehouse.bronze", "edgar_companyfacts")
EDGAR_SUBMISSIONS = TableDefinition("xbrl_lakehouse.bronze", "edgar_submissions")
INGEST_MANIFEST = TableDefinition("xbrl_lakehouse.bronze", "ingest_manifest")
