# Data sources

## Sri Lankan Fisheries Weather and Marine Dataset

Source: [Hugging Face dataset](https://huggingface.co/datasets/tharinduperera/sl-fisheries-weather-daily), CC BY 4.0. The dataset card credits Open-Meteo (ERA5 and ECMWF). The live repository currently publishes partitioned marine and weather Parquet plus `metadata/sites.csv`. `make fetch-data` inspects the live repository tree, records the revision and acquisition timestamp, and obtains a small development subset.

The observed Parquet marine schema is `site_id`, `date_local`, `model`, `snapshot_id`, `wave_height_max`, `wave_period_max`, and `wave_direction_dominant`. The registry currently lists 16 locations (15 harbour-kind entries and one coastal-area entry). See the generated audit rather than relying on a hard-coded site list. Retain the local date, model, and snapshot fields. Forecast snapshot identifiers are visible dates in the source, but the dataset does not provide a separately named forecast issuance timestamp; the interface does not invent one.

## WAVERYS

Product: [Global Ocean Waves Reanalysis](https://data.marine.copernicus.eu/product/GLOBAL_MULTIYEAR_WAV_001_032/description), product ID `GLOBAL_MULTIYEAR_WAV_001_032`, DOI `10.48670/moi-00022`. The official catalogue describes global reanalysis from 1980, 0.2° grid resolution, and 3-hourly wave quantities derived from the spectrum. It lists significant wave height, directions, period metrics, swell partitions, wind waves, Stokes drift, and sea-floor depth. `make discover-waverys` calls the current official catalogue before selection because dataset IDs, versions, variable names and availability must be discovered and validated. Selected data intervals should retain native cadence and coordinates.

The catalogue snapshot dated 2026-12-01 returned the gridded 3-hour dataset `cmems_mod_glo_wav_my_0.2deg_PT3H-i` (version `202411`), a monthly climatology dataset, and a static bathymetry dataset. The 3-hour gridded variable names include `VHM0` (m), `VMDR` (degrees; standard name says waves-from), `VTM02` and `VTPK` (s), primary and secondary swell and wind-wave height/period/direction variables, and Stokes drift components. These IDs and metadata are recorded in `data/manifests/waverys-catalogue.json`; catalogue state can change, so discovery is repeated before acquisition.

## ERA5 ocean waves

Dataset: [ERA5 hourly data on single levels](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels), DOI `10.24381/cds.adbb2d47`. The official current dataset form lists significant height of combined wind waves and swell, mean wave direction, and mean wave period. The provided adapter requests the ocean-wave variables on the ocean-wave grid, separately from any atmospheric wind fields. Do not treat wind direction as wave direction.

## Boundary and harbour metadata

The bundled Sri Lanka ADM0 boundary is attributed to [geoBoundaries gbOpen](https://www.geoboundaries.org/). Its GeoJSON has shape ID `54457186B30915884950511`, but the matching source release and license metadata are not included. The [current geoBoundaries API record](https://www.geoboundaries.org/api/current/gbOpen/LKA/ADM0/) reports shape ID `LKA-ADM0-77033457` and a CC BY-SA 2.0 license; it cannot establish the terms for the different bundled shape ID. Harbour coordinates and registry status come from the Hugging Face source registry. The `coordinate_source_url` fields provide per-location references.
