# Performance

Run `make benchmark` to record a local Parquet scan and atlas-generation time in `data/manifests/benchmark.json`. Results are host-specific and should not be compared across machines as service benchmarks.

The small development atlas JSON is generated locally from acquired Parquet rows. Its size can be inspected with `du -h web/public/data/atlas.json`. This browser payload is intended for the small profile; larger profiles should use the bounded local query API rather than being copied into the frontend JSON. The API limits series rows, date ranges, concurrent DuckDB work, and response deadlines; see [API scope and limits](api.md).
