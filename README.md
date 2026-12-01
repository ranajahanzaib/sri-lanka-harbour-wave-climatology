# LITTORAL — Sri Lanka Wave Atlas

_Explore the changing character of Sri Lanka's coastal waters._

LITTORAL is a scientific exploration platform for wave conditions around Sri Lanka. The atlas combines source-traceable harbour model estimates, a geospatial view of the verified site registry, date playback, seasonal summaries, threshold exploration, and model-to-model comparisons.

![LITTORAL — Sri Lanka Wave Atlas](docs/screenshots/overview.png)

> **Scope note:** The included dataset is a recent development subset of the Sri Lankan Fisheries Weather and Marine Dataset. It is not a 30-year climatology, an in-situ observation network, or a navigation and operational safety system.

## Current data coverage

The acquired subset contains **15 registered harbour locations** and **1 coastal area** (`16` verified sites total). Marine layers include:

- **ERA5 ocean reanalysis:** `2025-01-01` through `2026-11-25` (`11,104` rows, `era5_ocean`)
- **ECMWF WAM recent model:** `2026-10-01` through `2026-11-30` (`976` rows, `ecmwf_wam`)
- **ECMWF WAM forecast snapshots:** `2026-10-08` through `2026-12-07` (`5,936` rows across `54` distinct snapshot IDs, `ecmwf_wam`)

Dates and row counts are generated into [the dataset audit report](data/manifests/dataset-audit.json). The source's own field names are retained because the dataset card does not fully document units and aggregation semantics.

The harbour values are model-derived daily estimates, not buoy observations. The map plots the verified site registry points and those source values; it does not invent an interpolated ocean field. Global model cells near harbours do not resolve entrances, breakwaters, sheltering, or local refraction.

## Key features

- **Atlas:** Interactive Sri Lanka coastline map with verified coastal sites, source layer selection (`Reanalysis`, `Recent model`, `Forecast`), **Time Machine** date playback, selected-site daily series (`Height` / `Period`), circular directional mean (`R`), and CSV export.
- **Harbour profiles:** Inspect any registered harbour or coastal area, its verified coordinates, and its source-specific daily wave series.
- **Seasonal view:** Compare available daily records across the four documented Sri Lankan seasons (_First inter-monsoon_, _Southwest monsoon_, _Second inter-monsoon_, and _Northeast monsoon_); short coverage is explicitly labelled as insufficient for climate normals.
- **High-wave days:** Apply an interactive height threshold to daily records without bridging missing dates.
- **Model agreement:** Compare matched daily fields (`ERA5 ocean` vs. `ECMWF WAM`, `896` matched site-days) with signed and absolute difference metrics, labelled as model agreement rather than accuracy.
- **Methods & provenance:** Inspect source limitations, circular direction calculations, snapshot selection policies, seasonal-year rules, and attribution.
- **Read-only Parquet API:** Local Rust/Axum + DuckDB service (`/api/v1/*`) for querying raw Parquet partitions by harbour, date range, snapshot policy, monthly summary, and threshold exceedance.

## Screenshots

### Harbour profiles & daily series

Inspect individual harbour sampling points, coastal sector metadata, circular directional mean, and daily wave height or period series.

![Harbour profiles view](docs/screenshots/harbour-profiles.png)

### Seasonal distribution

Compare available daily records across Sri Lanka's four monsoon and inter-monsoon seasons.

![Seasonal distribution view](docs/screenshots/seasonal-view.png)

### High-wave threshold explorer

Filter daily records above a configurable wave-height threshold with explicit model and snapshot provenance.

![Threshold explorer view](docs/screenshots/high-wave-days.png)

### Model agreement

Compare paired daily fields between ERA5 ocean reanalysis and ECMWF WAM recent model estimates.

![Model agreement scatter comparison](docs/screenshots/model-agreement.png)

## Architecture

- **Frontend (`web/`):** Next.js 16 + React application (`littoral-atlas`) that renders the interactive atlas from generated JSON/GeoJSON assets (`/data/atlas.json`, `/data/sri-lanka-boundary.geojson`) or a configured Cloudflare Worker endpoint.
- **Data pipeline (`scripts/`):** Python 3.12+ (`uv`, DuckDB, Polars, PyArrow) scripts for reproducible dataset acquisition, validation, audit manifest generation, and atlas JSON export.
- **Backend API (`services/api/`):** Rust (`axum`, `duckdb`) read-only HTTP API (`littoral-api`) querying local Parquet partitions with strict parameter validation, concurrency limits, and query timeouts.
- **Edge delivery (`edge/`):** Optional Cloudflare Worker (`littoral-edge`) serving versioned atlas assets from R2.

## Run locally

Requirements: **Node.js 22+**, **pnpm**, **Python 3.12+**, **uv**, and the **Rust stable toolchain (Cargo)**.

```bash
make setup
make fetch-data
make process-data
make validate-data
make dev
make dev-api
```

- **Web app:** `http://localhost:3000` (`make dev`). `make fetch-data` downloads the small source-data profile; the first run requires internet access. Source files are stored under `data/raw/`, while reproducible manifests and generated atlas JSON are written to `data/manifests/` and `web/public/data/`.
- **Read-only API:** `http://127.0.0.1:8080` (`make dev-api`), or via Docker with `docker compose up --build api`. Start it after acquiring the harbour dataset.

### Example API queries

```bash
curl -s http://127.0.0.1:8080/api/v1/health
curl -s "http://127.0.0.1:8080/api/v1/harbours/galle/climatology?source=marine_reanalysis"
curl -s "http://127.0.0.1:8080/api/v1/harbours/galle/exceedance?source=marine_reanalysis&threshold=2.0"
curl -s "http://127.0.0.1:8080/api/v1/harbours/galle/series?source=marine_reanalysis&start=2025-01-01&end=2025-01-07"
```

### Useful commands

```bash
make fetch-standard        # source partitions from 2020 onward
make fetch-full            # all available Hugging Face partitions
make test                  # Python unit tests and Rust workspace tests
make build                 # Next.js build and Rust API check
make discover-waverys      # current Copernicus Marine catalogue metadata
make fetch-waverys         # requires catalogue-selected dataset/variables and credentials
make fetch-era5 YEAR=2025 MONTH=1
```

For Copernicus Marine API and ERA5 CDS API setup, see [data pipeline setup](docs/data-pipeline.md). Credentials stay server-side and out of the web package; no data is silently substituted when remote sources are unavailable.

## Testing

Run the Python unit tests, Rust workspace tests, and web build/lint checks:

```bash
make test
make build
pnpm --filter littoral-atlas lint
```

## Project references

- [Current capabilities and scope](docs/current-capabilities.md)
- [API routes and limits](docs/api.md)
- [Architecture](docs/architecture.md)
- [Data sources](docs/data-sources.md)
- [Scientific methodology](docs/scientific-methodology.md)
- [Limitations](docs/limitations.md)
- [Deployment](docs/deployment.md)

## Attribution

Harbour dataset: **Sri Lankan Fisheries Weather and Marine Dataset** (CC BY 4.0), with upstream attribution to **Open-Meteo** (ERA5 and ECMWF) as stated by its dataset card. Site coordinates and verification labels are used as published in its `metadata/sites.csv` registry. Country boundary: **geoBoundaries gbOpen, Sri Lanka ADM0**; see [data licensing](docs/data-licensing.md) for boundary license record status.

## License & Custom Work

[![Hire me](https://img.shields.io/badge/Open%20to%20work-work%40withrana.com-brightgreen)](mailto:work@withrana.com) [![LinkedIn](https://img.shields.io/badge/LinkedIn-workwithrana-0A66C2?style=flat&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/workwithrana)
[![Upwork](https://img.shields.io/badge/Upwork-Hire%20Me-14A800?style=flat&logo=upwork&logoColor=white)](https://www.upwork.com/freelancers/~01bbcf6edb91a8df5f)
[![Contra](https://img.shields.io/badge/Contra-Hire%20Me-000000?style=flat)](https://contra.com/ranajahanzaib/)

**License:** MIT, see [LICENSE](LICENSE). Free for personal, academic, and commercial use.

**Author:** Rana Jahanzaib

**Need this built for your stack?** Email me what you're working on: work@withrana.com
