"""Fetch a small, provenance-preserving subset of the public HF dataset."""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "tharinduperera/sl-fisheries-weather-daily"
API = f"https://huggingface.co/api/datasets/{REPO}"
RAW = ROOT / "data/raw/huggingface"


def get(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.stat().st_size:
        return
    for attempt in range(5):
        request = urllib.request.Request(url, headers={"User-Agent": "LITTORAL-Sri-Lanka-Wave-Atlas/0.1"})
        try:
            with urllib.request.urlopen(request, timeout=90) as response, destination.open("wb") as out:
                while chunk := response.read(1024 * 1024):
                    out.write(chunk)
            return
        except (OSError, urllib.error.URLError):
            destination.unlink(missing_ok=True)
            if attempt == 4:
                raise
            time.sleep(2**attempt)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("small", "standard", "full"), default="small")
    parser.add_argument("--from-year", type=int, default=2020)
    args = parser.parse_args()
    revision = json.load(urllib.request.urlopen(API, timeout=60)).get("sha")
    if not revision:
        raise RuntimeError("Hugging Face did not return a repository revision")
    info = json.load(urllib.request.urlopen(API + f"/tree/{revision}?recursive=true&expand=false", timeout=60))
    # A recent reanalysis year is a development slice; the dataset remains a distinct
    # model-derived source and is never represented as an observation.
    paths = {entry["path"] for entry in info if entry.get("type") == "file"}
    if args.profile == "small":
        wanted = [
            "metadata/sites.csv", "README.md",
            "data/marine_reanalysis/year=2025/marine.parquet", "data/marine_reanalysis/year=2026/marine.parquet",
            "data/marine_recent/year=2026/marine.parquet", "data/marine_forecasts/year=2026/marine.parquet",
            "data/weather_reanalysis/year=2025/weather.parquet", "data/weather_reanalysis/year=2026/weather.parquet",
            "data/weather_recent/year=2026/weather.parquet", "data/weather_forecasts/year=2026/weather.parquet",
        ]
    else:
        wanted = ["metadata/sites.csv", "README.md"]
        for path in sorted(paths):
            if not path.endswith(".parquet"):
                continue
            year_part = next((p for p in path.split("/") if p.startswith("year=")), None)
            year = int(year_part.split("=", 1)[1]) if year_part else None
            if args.profile == "full" or year is None or year >= args.from_year:
                wanted.append(path)
    downloaded = []
    for relative in wanted:
        if relative in paths:
            target = RAW / relative
            get(f"https://huggingface.co/datasets/{REPO}/resolve/{revision}/{relative}", target)
            checksum = hashlib.sha256(target.read_bytes()).hexdigest()
            source_oid = next((entry.get("oid") for entry in info if entry.get("path") == relative), None)
            downloaded.append({"path": relative, "bytes": target.stat().st_size, "sha256": checksum, "source_oid": source_oid})
    manifest = {
        "source": f"https://huggingface.co/datasets/{REPO}",
        "license": "CC-BY-4.0 (dataset card)", "revision": revision,
        "ingested_at_utc": datetime.now(UTC).isoformat(),
        "profile": args.profile, "from_year": args.from_year if args.profile == "standard" else None,
        "files": downloaded,
        "note": "Acquired model-derived dataset; forecast snapshots remain distinct. Coverage does not by itself constitute a long-term climatology.",
    }
    (ROOT / "data/manifests").mkdir(parents=True, exist_ok=True)
    (ROOT / f"data/manifests/huggingface-{args.profile}.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
