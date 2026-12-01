"""Validate acquired records and publish a small, traceable atlas payload."""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/huggingface"
PUBLISHED = ROOT / "web/public/data"


def circ_mean(degrees: list[float]) -> tuple[float | None, float]:
    """Circular mean and resultant length; angles are clockwise from north."""
    if not degrees:
        return None, 0.0
    angles = [math.radians(x % 360) for x in degrees]
    east = sum(math.sin(x) for x in angles) / len(angles)
    north = sum(math.cos(x) for x in angles) / len(angles)
    r = math.hypot(east, north)
    if r < 1e-8:
        return None, r
    return math.degrees(math.atan2(east, north)) % 360, r


def read_sites() -> list[dict]:
    with (RAW / "metadata/sites.csv").open(newline="") as stream:
        return list(csv.DictReader(stream))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--validate", action="store_true", help="fail on schema or referential issues")
    parser.add_argument("--profile", choices=("small", "standard", "full"), default="small")
    args = parser.parse_args()
    # Any newly processed dataset version invalidates prior publication markers.
    (ROOT / "data/manifests/r2-published.json").unlink(missing_ok=True)
    (ROOT / "data/manifests/current-manifest.json").unlink(missing_ok=True)
    files = sorted(RAW.glob("data/*/*/*.parquet"))
    if not files:
        raise SystemExit("No Parquet data found; run `make fetch-data` first")
    sites = read_sites()
    known = {s["site_id"] for s in sites}
    frames = []
    source_counts: Counter[str] = Counter()
    schemas: dict[str, list[str]] = {}
    for path in files:
        frame = pl.read_parquet(path)
        source = path.parts[-3]
        source_counts[source] += frame.height
        schemas[source] = frame.columns
        if "marine" in path.name:
            expected = {"site_id", "date_local", "model", "snapshot_id", "wave_height_max", "wave_period_max", "wave_direction_dominant"}
            missing = expected - set(frame.columns)
            if missing:
                raise ValueError(f"Unexpected marine schema in {path}: missing {sorted(missing)}")
            frames.append(frame.with_columns(pl.lit(source).alias("source_class")))
    if not frames:
        raise SystemExit("No marine records found in downloaded data")
    data = pl.concat(frames, how="diagonal_relaxed").with_columns(
        pl.col("date_local").str.to_date(strict=False),
        pl.col("wave_height_max").cast(pl.Float64, strict=False),
        pl.col("wave_period_max").cast(pl.Float64, strict=False),
        pl.col("wave_direction_dominant").cast(pl.Float64, strict=False),
    )
    unknown = sorted(set(data.get_column("site_id").drop_nulls().unique().to_list()) - known)
    if args.validate and unknown:
        raise ValueError(f"Records reference sites absent from registry: {unknown}")
    duplicate_keys = ["site_id", "date_local", "model", "snapshot_id", "source_class"]
    duplicate_rows = data.height - data.select(duplicate_keys).unique().height
    # Both 0° and 360° encode north in source angle conventions; preserve 360° raw.
    invalid_direction = data.filter(pl.col("wave_direction_dominant").is_not_null() & ((pl.col("wave_direction_dominant") < 0) | (pl.col("wave_direction_dominant") > 360))).height
    data = data.join(pl.DataFrame(sites).select("site_id", "name", "lat_sea", "lon_sea", "coastal_sector", "verification_status"), on="site_id", how="left")

    marine_records = data.sort(["date_local", "site_id", "snapshot_id"]).to_dicts()
    for row in marine_records:
        row["date_local"] = row["date_local"].isoformat() if isinstance(row["date_local"], date) else None
        for key in ("wave_height_max", "wave_period_max", "wave_direction_dominant"):
            if row.get(key) is not None and not math.isfinite(row[key]):
                row[key] = None
    dates = [d for d in data.get_column("date_local").drop_nulls().to_list()]
    sites_seen = set(data.get_column("site_id").drop_nulls().to_list())
    by_source = {}
    for source in sorted(set(data.get_column("source_class").to_list())):
        subset = data.filter(pl.col("source_class") == source)
        by_source[source] = {
            "rows": subset.height,
            "date_start": str(subset.get_column("date_local").min()),
            "date_end": str(subset.get_column("date_local").max()),
            "models": sorted(subset.get_column("model").drop_nulls().unique().to_list()),
            "sites": sorted(subset.get_column("site_id").drop_nulls().unique().to_list()),
            "missing": {c: subset.get_column(c).null_count() for c in ["wave_height_max", "wave_period_max", "wave_direction_dominant"]},
        }
        unique_site_days = subset.select(["site_id", "date_local"]).unique().height
        days = (subset.get_column("date_local").max() - subset.get_column("date_local").min()).days + 1
        expected_site_days = len(sites) * days
        by_source[source].update({
            "unique_site_local_days": unique_site_days,
            "expected_registry_site_days_in_date_span": expected_site_days,
            "site_day_coverage_percent": round(100 * unique_site_days / expected_site_days, 2) if expected_site_days else None,
            "multi_snapshot_site_days": subset.group_by(["site_id", "date_local", "model"]).len().filter(pl.col("len") > 1).height,
            "distinct_snapshot_ids": subset.get_column("snapshot_id").drop_nulls().n_unique(),
        })
    quality = {
        "marine_rows": data.height, "duplicate_key_rows": duplicate_rows,
        "unknown_site_ids": unknown, "invalid_direction_rows": invalid_direction,
        "missing_values": {c: data.get_column(c).null_count() for c in ["wave_height_max", "wave_period_max", "wave_direction_dominant"]},
        "direction_360_equivalent_to_zero_rows": data.filter(pl.col("wave_direction_dominant") == 360).height,
        "source_files": source_counts,
    }
    report = {
        "dataset": "Sri Lankan Fisheries Weather and Marine Dataset",
        "source": "https://huggingface.co/datasets/tharinduperera/sl-fisheries-weather-daily",
        "license": "CC BY 4.0", "dataset_attribution": "Open-Meteo (ERA5 and ECMWF); dataset card",
        "processing_time_utc": datetime.now(UTC).isoformat(),
        "revision": json.loads((ROOT / f"data/manifests/huggingface-{args.profile}.json").read_text()).get("revision"),
        "profile": f"{args.profile} profile; records limited to downloaded source files",
        "registry": {"site_count": len(sites), "harbour_count": sum(s["site_kind"] == "harbour" for s in sites), "coastal_area_count": sum(s["site_kind"] != "harbour" for s in sites), "verified_count": sum(s["verification_status"] == "verified" for s in sites)},
        "date_start": str(min(dates)) if dates else None, "date_end": str(max(dates)) if dates else None,
        "unique_sites_seen": len(sites_seen), "sources": by_source, "quality": quality,
        "schema": schemas,
        "limitations": ["These are model-derived daily harbour estimates, not buoy observations.", "The current acquisition is a recent development subset and does not support a 1991–2020 climatology.", "Snapshot identity is retained; forecast snapshots must be selected explicitly and not counted as independent days.", "Dataset field names are preserved. The dataset card does not describe all aggregation semantics or units."],
    }
    PUBLISHED.mkdir(parents=True, exist_ok=True)
    (PUBLISHED / "atlas.json").write_text(json.dumps({"manifest": report, "sites": sites, "records": marine_records}, allow_nan=False, separators=(",", ":")) + "\n")
    (ROOT / "data/manifests/dataset-audit.json").write_text(json.dumps(report, indent=2, default=dict) + "\n")
    print(json.dumps(report, indent=2, default=dict))
    if args.validate and (unknown or invalid_direction):
        raise SystemExit("Validation failed; see dataset-audit.json")


if __name__ == "__main__":
    main()
