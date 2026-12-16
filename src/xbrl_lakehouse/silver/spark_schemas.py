from pyspark.sql.types import (
    ArrayType,
    MapType,
    StringType,
    StructField,
    StructType,
)

# An xBRL-JSON report (ADR 13): facts keyed by ID, each a value and its
# dimensions, core (concept, entity, period, unit, language) and taxonomy-defined
# (axis QName to member QName) alike. Every value is read as text; the parser
# casts it, so a value that is not a number nulls only itself.
XBRL_JSON_FACT = StructType(
    [
        StructField("value", StringType()),
        StructField("dimensions", MapType(StringType(), StringType())),
    ]
)

XBRL_JSON = StructType(
    [
        StructField(
            "documentInfo",
            StructType(
                [StructField("namespaces", MapType(StringType(), StringType()))]
            ),
        ),
        StructField("facts", MapType(StringType(), XBRL_JSON_FACT)),
    ]
)

# A filings.xbrl.org index file: filings, each with its entity's ID, and the
# entities with their LEIs and names. Only the fields Silver reads.
ESEF_INDEX_FILING = StructType(
    [
        StructField(
            "attributes",
            StructType(
                [
                    StructField(name, StringType())
                    for name in (
                        "fxo_id",
                        "period_end",
                        "country",
                        "published",
                        "date_added",
                        "viewer_url",
                        "report_url",
                    )
                ]
            ),
        ),
        StructField(
            "relationships",
            StructType(
                [
                    StructField(
                        "entity",
                        StructType(
                            [
                                StructField(
                                    "data",
                                    StructType([StructField("id", StringType())]),
                                )
                            ]
                        ),
                    )
                ]
            ),
        ),
    ]
)

ESEF_INDEX_ENTITY = StructType(
    [
        StructField("id", StringType()),
        StructField(
            "attributes",
            StructType(
                [
                    StructField("identifier", StringType()),
                    StructField("name", StringType()),
                ]
            ),
        ),
    ]
)

ESEF_INDEX_JSON = StructType(
    [
        StructField("data", ArrayType(ESEF_INDEX_FILING)),
        StructField("included", ArrayType(ESEF_INDEX_ENTITY)),
    ]
)
