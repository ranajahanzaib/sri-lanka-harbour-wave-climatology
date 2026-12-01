"""Measure current Parquet scan throughput and atlas build time on local data."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    files = sorted((ROOT / "data/raw/huggingface/data").rglob("marine.parquet"))
    if not files:
        raise SystemExit("No downloaded Parquet files; run `make fetch-data` first")
    size = sum(p.stat().st_size for p in files)
    started = time.perf_counter()
    rows = pl.scan_parquet([str(p) for p in files]).select(pl.len()).collect(engine="streaming").item()
    scan_seconds = time.perf_counter() - started
    started = time.perf_counter()
    subprocess.run([sys.executable, "scripts/process_data.py", "--profile", "small"], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    build_seconds = time.perf_counter() - started
    result = {
        "measured_at_utc": datetime.now(UTC).isoformat(),
        "profile": "small",
        "input_files": len(files), "input_bytes": size, "input_rows": rows,
        "parquet_scan_seconds": round(scan_seconds, 4),
        "parquet_scan_rows_per_second": round(rows / scan_seconds, 1) if scan_seconds else None,
        "process_data_wall_seconds": round(build_seconds, 4),
        "host_specific": True,
    }
    target = ROOT / "data/manifests/benchmark.json"
    target.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
