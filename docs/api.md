# API

LITTORAL has two read-only API layers. The Axum/DuckDB origin queries acquired harbour Parquet data. The Cloudflare Worker serves versioned atlas assets from R2; it does not proxy the Axum query service. The static frontend also works with the locally generated assets.

## Axum and DuckDB origin

Run from the repository root:

```bash
make dev-api
```

The default listener is `127.0.0.1:8080`. Override it with `LITTORAL_API_BIND`; set `LITTORAL_PROJECT_ROOT` when launching the process outside the repository root. The source glob is assembled only from a fixed source allowlist. Site IDs, ISO dates, date ranges, and finite thresholds are validated; values are bound parameters, never SQL fragments.

| Endpoint                                     | Behavior                                                                                                                                             |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GET /api/v1/health`                         | Process health and read-only mode.                                                                                                                   |
| `GET /api/v1/datasets`                       | Dataset audit manifest and source revision.                                                                                                          |
| `GET /api/v1/harbours`                       | Verified site registry from the generated atlas payload.                                                                                             |
| `GET /api/v1/harbours/{site_id}/series`      | Parquet series; supports `source`, `start`, `end`, and `snapshot=latest\|earliest\|same-day\|fixed-lead\|all`; fixed lead also requires `lead_days`. |
| `GET /api/v1/harbours/{site_id}/climatology` | Available sample means, median, P95, periods, and count grouped by calendar month.                                                                   |
| `GET /api/v1/harbours/{site_id}/exceedance`  | Empirical fraction of valid daily rows greater than or equal to `threshold`.                                                                         |

The origin limits each series response to 5,000 rows, date ranges to ten years, concurrent DuckDB work to four operations, and each operation to a 15-second response deadline. Native DuckDB work that has already started cannot be force-cancelled by Tokio's timeout; the semaphore bounds concurrent work while that query finishes. API responses use `Cache-Control: no-store` because dataset version is output metadata rather than a versioned request path. Forecast climatology and exceedance select one latest snapshot per site, model, and valid date. Exceedance probability is sample-based, not time-weighted.

The current endpoint subset is described by [OpenAPI](openapi.yaml). Responses include the acquired source revision and permissive read-only CORS headers. The endpoints report source field names and values; the upstream source does not fully specify units or aggregation semantics. Calendar-month summaries over a short development subset are descriptive samples, not climatological normals. Trend, anomaly, return-level, and inferential endpoints are not provided.

## Static asset API

The frontend reads `/data/atlas.json` and `/data/sri-lanka-boundary.geojson` locally, or loads a Worker `/v1/manifest` and allowlisted versioned assets when `NEXT_PUBLIC_LITTORAL_API_BASE_URL` is configured. See [deployment](deployment.md) for R2 publication and Worker setup. These Worker routes deliver assets; they do not execute analytical queries.

## API scope

The API does not provide authentication, rate limiting, origin authentication, production request tracing, or a hosted Axum deployment. CSV export is available in the frontend, not as an API endpoint. Static mode uses the generated dataset and does not accept arbitrary analysis queries.
