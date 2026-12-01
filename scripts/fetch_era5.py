"""Fetch an explicit ERA5 wave subset using the official CDS API client."""
import argparse
import calendar
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET = "reanalysis-era5-single-levels"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--year", type=int, required=True)
    p.add_argument("--month", type=int, required=True)
    p.add_argument("--variables", nargs="+", default=["significant_height_of_combined_wind_waves_and_swell", "mean_wave_direction", "mean_wave_period"])
    p.add_argument("--west", type=float, default=75)
    p.add_argument("--east", type=float, default=86)
    p.add_argument("--south", type=float, default=3)
    p.add_argument("--north", type=float, default=13)
    p.add_argument("--format", choices=["netcdf", "grib"], default="netcdf")
    args = p.parse_args()
    if not 1 <= args.month <= 12:
        p.error("month must be 1–12")
    try:
        import cdsapi
    except ImportError as exc:
        raise SystemExit("Install the remote extra with `uv sync --extra remote`") from exc
    if not (os.getenv("CDSAPI_KEY") or (Path.home() / ".cdsapirc").exists()):
        raise SystemExit("Configure CDS API credentials using the official CDS instructions; the dataset terms must also be accepted in your CDS account.")
    days = [f"{d:02d}" for d in range(1, calendar.monthrange(args.year, args.month)[1] + 1)]
    request = {
        "product_type": ["reanalysis"],
        "variable": args.variables,
        "year": [str(args.year)], "month": [f"{args.month:02d}"],
        "day": days, "time": [f"{h:02d}:00" for h in range(24)],
        "area": [args.north, args.west, args.south, args.east],
        "data_format": args.format,
    }
    target_dir = ROOT / "data/raw/era5/ocean_waves" / f"year={args.year}" / f"month={args.month:02d}"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / ("era5_waves.nc" if args.format == "netcdf" else "era5_waves.grib")
    if target.exists() and target.stat().st_size:
        print(f"Already present: {target}")
        return
    cdsapi.Client(url=os.getenv("CDSAPI_URL"), key=os.getenv("CDSAPI_KEY")).retrieve(DATASET, request, str(target))
    print(f"Saved {target}; preserve native ERA5 hourly cadence and 0.5° ocean-wave grid metadata.")


if __name__ == "__main__":
    main()
