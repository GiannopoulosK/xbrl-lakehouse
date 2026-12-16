from xbrl_lakehouse.common.tables import TableDefinition

# One per Bronze stream, named like the stream and its table. Bronze only appends,
# so there are no merge keys.
EDGAR_COMPANYFACTS = TableDefinition(
    package="xbrl_lakehouse.bronze", name="edgar_companyfacts"
)
EDGAR_SUBMISSIONS = TableDefinition(
    package="xbrl_lakehouse.bronze", name="edgar_submissions"
)
ESEF_INDEX = TableDefinition(package="xbrl_lakehouse.bronze", name="esef_index")
ESEF_XBRL_JSON = TableDefinition(package="xbrl_lakehouse.bronze", name="esef_xbrl_json")
ECB_EXR = TableDefinition(package="xbrl_lakehouse.bronze", name="ecb_exr")
INGEST_MANIFEST = TableDefinition(
    package="xbrl_lakehouse.bronze", name="ingest_manifest"
)

# Not a stream: quarter ZIPs are read by FinancialStatementsLoader (ADR 12).
EDGAR_FSDS = TableDefinition(package="xbrl_lakehouse.bronze", name="edgar_fsds")
