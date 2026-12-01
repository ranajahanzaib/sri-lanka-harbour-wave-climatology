# Data pipeline and setup

## Local profile

```bash
make setup
make fetch-data
make process-data
make validate-data
```

`fetch_data.py` queries the live Hugging Face file tree, downloads to a temporary file only when a target is absent or empty, retries failed requests, retains raw Parquet/CSV, and writes a manifest with repository revision, source URL, file sizes, profile, and UTC ingestion time. Profiles: `small` (2025–2026 development data), `standard` (partitions from `--from-year`, default 2020), and `full` (all source partitions available at acquisition time). A full profile is not a claim of climatological adequacy; review its audit and coverage.

`process_data.py` validates the marine schema, checks registry referential integrity and direction bounds (0° and 360° both retained as north), reports missing values and duplicate source keys, and creates `data/manifests/dataset-audit.json` and `web/public/data/atlas.json`. It retains source snapshot rows rather than deduplicating forecasts.

## WAVERYS catalogue and subset

Install remote clients with `uv sync --extra remote`. Configure `COPERNICUSMARINE_SERVICE_USERNAME` and `COPERNICUSMARINE_SERVICE_PASSWORD` from your Copernicus Marine account; alternatively use the official credentials file. Run `make discover-waverys`, inspect `data/manifests/waverys-catalogue.json`, then select a current `--dataset-id` and exact variables verified in the official catalogue:

```bash
uv run python scripts/fetch_waverys.py --start 2025-01-01 --end 2025-01-07
```

By default the adapter selects the current catalogue's 3-hour gridded dataset, default part, and available variables. It accepts `WAVERYS_DATASET_ID` and `WAVERYS_VARIABLES` overrides, validates both against the current catalogue, pins the returned version, and writes an acquisition manifest. The default regional extent is 75–86°E and 3–13°N. Verify returned coordinates, variable attributes, and cadence before analysis.

## ERA5 CDS API

Create a CDS account, accept the dataset's terms on its official page, and configure the latest CDS API credentials as described in the [official CDS API guide](https://cds.climate.copernicus.eu/en/how-to-api). The Python adapter supports one month per request to keep jobs resumable and paths partitioned:

```bash
make fetch-era5 YEAR=2025 MONTH=1
```

Set `CDSAPI_URL` and `CDSAPI_KEY` in the local environment or configure the official `~/.cdsapirc`. NetCDF is the default; GRIB is optional. Each request includes hourly ocean-wave fields, a bounded geographic area, and is saved under `data/raw/era5/ocean_waves/year=YYYY/month=MM/`. Review actual file coordinates/metadata; do not merge the atmosphere and ocean-wave grids.

## Profiles and publication

The R2 publisher creates immutable versioned assets and updates the current manifest after upload; see [deployment](deployment.md). Remote publication requires an authorized Cloudflare account. Browser code does not read source-acquisition or R2 credentials.
