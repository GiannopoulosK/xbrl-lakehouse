from xbrl_lakehouse.common.tables import TableDefinition

# One per Bronze stream, named like the stream and its table. Bronze only appends,
# so there are no merge keys.
EDGAR_COMPANYFACTS = TableDefinition(
    package="xbrl_lakehouse.bronze", name="edgar_companyfacts"
)
EDGAR_SUBMISSIONS = TableDefinition(
    package="xbrl_lakehouse.bronze", name="edgar_submissions"
)
INGEST_MANIFEST = TableDefinition(
    package="xbrl_lakehouse.bronze", name="ingest_manifest"
)
