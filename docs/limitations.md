# Limitations

- The current acquisition is a recent development subset spanning 2025–2026, not the preferred 1991–2020 normal period.
- Harbour wave fields are model-derived daily summaries, not measured buoy observations; source field units and complete aggregation semantics are not documented in the data card.
- Forecast snapshots remain separate and do not expose forecast issue time separately from the snapshot identifier.
- Site registry coordinates are verified according to that source's own registry status, but local harbour conditions and model-cell locations are not independently validated here.
- There is no WAVERYS or direct ERA5 gridded field in the current published atlas payload. WAVERYS discovery/acquisition requires user credentials and a catalogue-verified dataset/variable selection. ERA5 requires CDS account credentials and accepted terms.
- The current map does not provide a spatial ocean field, bathymetry, land mask, or animated wave propagation traces.
- Seasonal groupings are descriptive with short time coverage. A circular moving-block bootstrap for sample means and a coverage-aware monthly anomaly helper are available in the scientific library, but they are not published as atlas results. Long-term trends, extreme-value return periods, and independent validation are not implemented.
- The local Axum/DuckDB origin exposes read-only registry, series, monthly summary, and threshold-exceedance routes with a documented OpenAPI subset. It has no export endpoint, authentication, rate limiting, deployable production origin, or hard cancellation of native queries after its response deadline.
- R2/Workers publishing and local Docker configuration exist, but no remote publication, production deployment, or operational rollback workflow has been verified.
- This research atlas is not for maritime navigation or operational safety.
