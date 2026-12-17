CREATE TABLE dim_mapping (
    mapping_id text NOT NULL,
    mapping_version integer NOT NULL,
    mapping_rationale text,
    PRIMARY KEY (mapping_id, mapping_version)
);

COMMENT ON COLUMN dim_mapping.mapping_id IS
    'Stable key, metric:taxonomy:concept[:entity[:dimensions]]';
COMMENT ON COLUMN dim_mapping.mapping_version IS
    'Version of the mapping, increased on any change';
COMMENT ON COLUMN dim_mapping.mapping_rationale IS
    'Why the concept maps to the metric';
