from pyspark.sql import Column, functions as sf


class KeyHash:
    """Row keys: SHA-256 of the parts that identify a row, as hex.

    The parts are cast to string and joined with "|". A null part hashes as an empty
    string, so it keeps its place: an instant's missing period start gives
    "a||2024-09-28", never "a|2024-09-28", which would equal a shorter key.
    """

    SEPARATOR = "|"

    @staticmethod
    def sha256(*parts: Column) -> Column:
        return sf.sha2(
            sf.concat_ws(
                KeyHash.SEPARATOR,
                *(sf.coalesce(part.cast("string"), sf.lit("")) for part in parts),
            ),
            256,
        )
