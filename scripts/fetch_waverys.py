"""Acquire a regional WAVERYS subset using dataset and variable names discovered live."""
import argparse
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = "GLOBAL_MULTIYEAR_WAV_001_032"


def safe(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [safe(x) for x in value]
    if isinstance(value, dict):
        return {str(k): safe(v) for k, v in value.items()}
    if hasattr(value, "model_dump"):
        return safe(value.model_dump(mode="json"))
    if hasattr(value, "__dict__"):
        return safe({k: v for k, v in vars(value).items() if not k.startswith("_")})
    return str(value)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset-id", default=os.getenv("WAVERYS_DATASET_ID"))
    p.add_argument("--variables", nargs="+", default=os.getenv("WAVERYS_VARIABLES", "").split())
    p.add_argument("--start", default="2025-01-01")
    p.add_argument("--end", default="2025-01-07")
    p.add_argument("--west", type=float, default=75)
    p.add_argument("--east", type=float, default=86)
    p.add_argument("--south", type=float, default=3)
    p.add_argument("--north", type=float, default=13)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    try:
        import copernicusmarine
    except ImportError as exc:
        raise SystemExit("Install the remote extra with `uv sync --extra remote`") from exc

    catalogue = safe(copernicusmarine.describe(product_id=PRODUCT, show_all_versions=True, raise_on_error=True))
    product = next((x for x in catalogue.get("products", []) if x.get("product_id") == PRODUCT), None)
    if not product:
        raise SystemExit(f"Product {PRODUCT} was not returned by the official catalogue")
    datasets = product.get("datasets", [])
    dataset = next((d for d in datasets if d.get("dataset_id") == args.dataset_id), None) if args.dataset_id else next((d for d in datasets if "PT3H" in d.get("dataset_id", "")), None)
    if not dataset:
        available = ", ".join(d.get("dataset_id", "") for d in datasets)
        raise SystemExit(f"Choose a current catalogue dataset id. Available: {available}")
    versions = dataset.get("versions", [])
    if not versions:
        raise SystemExit(f"No current versions returned for {dataset.get('dataset_id')}")
    version = versions[-1]
    part = next((x for x in version.get("parts", []) if x.get("name") == "default"), version["parts"][0])
    service = next((s for s in part.get("services", []) if s.get("service_short_name") == "geoseries"), None)
    if not service:
        raise SystemExit("The selected dataset does not expose the expected gridded geoseries service")
    available = {v.get("short_name"): v for v in service.get("variables", [])}
    if args.variables:
        missing = sorted(set(args.variables) - set(available))
        if missing:
            raise SystemExit(f"Variables are not in the selected live dataset: {missing}; available: {sorted(available)}")
        variables = args.variables
    else:
        variables = list(available)
    if not variables:
        raise SystemExit("No variables are available for this dataset part")

    out = ROOT / "data/raw/waverys"
    out.mkdir(parents=True, exist_ok=True)
    result = copernicusmarine.subset(
        dataset_id=dataset["dataset_id"], dataset_version=version["label"], dataset_part=part["name"],
        variables=variables, minimum_longitude=args.west, maximum_longitude=args.east,
        minimum_latitude=args.south, maximum_latitude=args.north,
        start_datetime=args.start, end_datetime=args.end,
        coordinates_selection_method="inside", output_directory=out,
        file_format="netcdf", skip_existing=True, dry_run=args.dry_run,
        disable_progress_bar=False,
    )
    files = []
    for path in out.rglob("*.nc"):
        files.append({"path": str(path.relative_to(ROOT)), "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    manifest = {
        "product_id": PRODUCT, "doi": "10.48670/moi-00022", "dataset_id": dataset["dataset_id"],
        "dataset_version": version["label"], "part": part["name"], "service": service["service_short_name"],
        "variables": [{"short_name": n, "standard_name": available[n].get("standard_name"), "units": available[n].get("units")} for n in variables],
        "subset": {"start": args.start, "end": args.end, "west": args.west, "east": args.east, "south": args.south, "north": args.north},
        "retrieved_at_utc": datetime.now(UTC).isoformat(), "dry_run": args.dry_run,
        "catalogue_dataset_version": version["label"], "files": files, "tool_result": safe(result),
    }
    target = ROOT / "data/manifests/waverys-ingestion.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
