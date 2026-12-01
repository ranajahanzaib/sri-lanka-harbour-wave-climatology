"""Discover current WAVERYS datasets and variables via Copernicus catalogue."""
import json
from datetime import UTC, datetime
from pathlib import Path

PRODUCT = "GLOBAL_MULTIYEAR_WAV_001_032"
ROOT = Path(__file__).resolve().parents[1]


def safe(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple, set)):
        return [safe(x) for x in value]
    if isinstance(value, dict):
        return {str(k): safe(v) for k, v in value.items()}
    if hasattr(value, "model_dump"):
        return safe(value.model_dump(mode="json"))
    if hasattr(value, "__dict__"):
        return safe({k: v for k, v in vars(value).items() if not k.startswith("_")})
    return str(value)


def main():
    try:
        import copernicusmarine
    except ImportError as exc:
        raise SystemExit("Install the remote extra with `uv sync --extra remote`") from exc
    catalogue = copernicusmarine.describe(product_id=PRODUCT, show_all_versions=True, raise_on_error=True)
    raw = safe(catalogue)
    products = raw.get("products", []) if isinstance(raw, dict) else []
    product = next((x for x in products if x.get("product_id") == PRODUCT), {})
    datasets = []
    for dataset in product.get("datasets", []):
        versions = dataset.get("versions", [])
        current = versions[-1] if versions else {}
        parts = []
        for part in current.get("parts", []):
            services = []
            for service in part.get("services", []):
                variables = []
                for variable in service.get("variables", []):
                    coords = variable.get("coordinates", [])
                    time_coord = next((c for c in coords if c.get("coordinate_id") == "time"), {})
                    variables.append({"short_name": variable.get("short_name"), "standard_name": variable.get("standard_name"), "units": variable.get("units"), "time_step_ms": time_coord.get("step")})
                services.append({"name": service.get("service_short_name"), "format": service.get("service_format"), "variables": variables})
            parts.append({"name": part.get("name"), "services": services})
        datasets.append({"dataset_id": dataset.get("dataset_id"), "version": current.get("label"), "parts": parts})
    output = {
        "product_id": PRODUCT,
        "doi": "10.48670/moi-00022",
        "catalogue_checked_utc": datetime.now(UTC).isoformat(),
        "product_title": product.get("title"),
        "product_description": product.get("description"),
        "datasets": datasets,
        "catalogue": raw,
        "selection_guidance": "Current dataset ids, versions, variable units and time step are from the official catalogue. Direction variables use source conventions recorded in their standard names.",
    }
    target = ROOT / "data/manifests/waverys-catalogue.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(output, indent=2) + "\n")
    display = []
    for dataset in datasets:
        parts = []
        for part in dataset["parts"]:
            services = []
            for service in part["services"]:
                steps = sorted({v["time_step_ms"] for v in service["variables"] if v["time_step_ms"] is not None})
                services.append({"name": service["name"], "format": service["format"], "variable_count": len(service["variables"]), "time_steps_ms": steps})
            parts.append({"name": part["name"], "services": services})
        display.append({"dataset_id": dataset["dataset_id"], "version": dataset["version"], "parts": parts})
    print(json.dumps({"product_id": PRODUCT, "doi": output["doi"], "catalogue_checked_utc": output["catalogue_checked_utc"], "datasets": display}, indent=2))


if __name__ == "__main__":
    main()
