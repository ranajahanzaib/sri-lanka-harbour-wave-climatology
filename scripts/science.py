"""Reusable, dependency-light scientific methods for LITTORAL."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta
from itertools import pairwise
from math import atan2, cos, degrees, hypot, isfinite, radians, sin
from random import Random
from zoneinfo import ZoneInfo


def circular_mean(values: Iterable[float], *, min_resultant: float = 0.05) -> tuple[float | None, float, int]:
    if not isfinite(min_resultant) or not 0 <= min_resultant <= 1:
        raise ValueError("min_resultant must be between 0 and 1")
    raw = [float(v) for v in values]
    if not all(isfinite(value) for value in raw):
        raise ValueError("directions must be finite")
    angles = [radians(v % 360) for v in raw]
    if not angles:
        return None, 0.0, 0
    x = sum(sin(a) for a in angles) / len(angles)
    y = sum(cos(a) for a in angles) / len(angles)
    resultant = hypot(x, y)
    if resultant < min_resultant:
        return None, resultant, len(angles)
    mean = degrees(atan2(x, y)) % 360
    if min(mean, 360 - mean) < 1e-12:
        mean = 0.0
    return mean, resultant, len(angles)


def directional_components(direction_deg: float, *, convention: str) -> tuple[float, float]:
    direction = float(direction_deg)
    if not isfinite(direction):
        raise ValueError("direction must be finite")
    direction %= 360
    if convention == "from":
        direction = (direction + 180) % 360
    elif convention != "propagation":
        raise ValueError("direction convention must be 'from' or 'propagation'")
    theta = radians(direction)
    return sin(theta), cos(theta)  # eastward, northward


def circular_difference(a: float, b: float) -> float:
    """Signed shortest angle a-b in [-180, 180)."""
    first, second = float(a), float(b)
    if not isfinite(first) or not isfinite(second):
        raise ValueError("directions must be finite")
    return (first - second + 180) % 360 - 180


def interpolate_direction(a: float, b: float, weight: float) -> float | None:
    if not all(isfinite(float(value)) for value in (a, b, weight)) or not 0 <= weight <= 1:
        raise ValueError("directions must be finite and weight must be between 0 and 1")
    aa, bb = radians(a % 360), radians(b % 360)
    x = (1 - weight) * sin(aa) + weight * sin(bb)
    y = (1 - weight) * cos(aa) + weight * cos(bb)
    if hypot(x, y) < 1e-8:
        return None
    return degrees(atan2(x, y)) % 360


def select_snapshots(rows: Sequence[dict], policy: str, *, lead_day: int | None = None) -> list[dict]:
    """Select one row per site/model/valid day, preserving raw input rows."""
    if policy == "as-issued":
        raise ValueError("As-issued reconstruction requires issuance timestamps not present in this source")
    if policy == "fixed-lead" and lead_day is None:
        raise ValueError("fixed-lead selection requires lead_day")
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        groups[(row.get("site_id"), row.get("model"), row.get("date_local"))].append(row)
    chosen = []
    for group in groups.values():
        if policy in ("latest", "earliest"):
            available = [r for r in group if r.get("snapshot_id") not in (None, "historical")]
            if not available:
                chosen.extend(group)
                continue
            available.sort(key=lambda r: str(r["snapshot_id"]))
            chosen.append(available[-1] if policy == "latest" else available[0])
        elif policy == "same-day":
            chosen.extend(r for r in group if r.get("snapshot_id") == r.get("date_local"))
        elif policy == "fixed-lead":
            candidates = []
            for row in group:
                try:
                    valid = date.fromisoformat(str(row["date_local"]))
                    issue = date.fromisoformat(str(row["snapshot_id"]))
                except (ValueError, TypeError, KeyError):
                    continue
                if (valid - issue).days == lead_day:
                    candidates.append(row)
            chosen.extend(candidates)
        else:
            raise ValueError(f"Unknown snapshot policy: {policy}")
    return sorted(chosen, key=lambda r: (str(r.get("date_local")), str(r.get("site_id")), str(r.get("model"))))


def season_for_date(day: date) -> tuple[str, int]:
    month = day.month
    if month in (3, 4):
        return "First inter-monsoon", day.year
    if 5 <= month <= 9:
        return "Southwest monsoon", day.year
    if month in (10, 11):
        return "Second inter-monsoon", day.year
    return "Northeast monsoon", day.year if month == 12 else day.year - 1


def local_day(timestamp: datetime, timezone: str = "Asia/Colombo") -> date:
    if timestamp.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    return timestamp.astimezone(ZoneInfo(timezone)).date()


def nearest_ocean_cell(harbour: tuple[float, float], grid: Sequence[tuple[float, float]], ocean_mask: Sequence[bool], max_distance_km: float) -> tuple[int, float]:
    """Find a valid ocean cell using haversine distance; coordinates are lon,lat."""
    if len(grid) != len(ocean_mask):
        raise ValueError("grid and ocean mask sizes differ")
    if not -180 <= harbour[0] <= 180 or not -90 <= harbour[1] <= 90:
        raise ValueError("invalid harbour coordinate")
    if not isfinite(max_distance_km) or max_distance_km < 0:
        raise ValueError("max_distance_km must be a finite non-negative value")
    for (longitude, latitude), valid in zip(grid, ocean_mask):
        if valid and (
            not isfinite(longitude)
            or not isfinite(latitude)
            or not -180 <= longitude <= 180
            or not -90 <= latitude <= 90
        ):
            raise ValueError("valid ocean grid cells must have finite geographic coordinates")
    lon1, lat1 = map(radians, harbour[0:2])
    candidates = []
    for index, ((lon2d, lat2d), valid) in enumerate(zip(grid, ocean_mask)):
        if not valid:
            continue
        lon2, lat2 = radians(lon2d), radians(lat2d)
        dlat, dlon = lat2 - lat1, lon2 - lon1
        h = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
        km = 6371.0088 * 2 * atan2(h**0.5, (1 - h) ** 0.5)
        candidates.append((km, index))
    if not candidates:
        raise ValueError("no valid ocean cells")
    distance, index = min(candidates)
    if distance > max_distance_km:
        raise ValueError(f"nearest ocean cell is {distance:.1f} km away (limit {max_distance_km:.1f} km)")
    return index, distance


def detect_daily_events(
    rows: Sequence[dict],
    threshold: float,
    min_days: int = 1,
    *,
    coverage_start: date | None = None,
    coverage_end: date | None = None,
) -> list[dict]:
    """Daily threshold episodes; gaps and missing values split events, never bridge them."""
    if min_days < 1:
        raise ValueError("min_days must be at least one")
    if not isfinite(threshold):
        raise ValueError("threshold must be finite")
    ordered = sorted(rows, key=lambda r: r["date"])
    events: list[list[dict]] = []
    active: list[dict] = []
    previous: date | None = None
    for row in ordered:
        current = date.fromisoformat(str(row["date"]))
        value = row.get("value")
        if value is not None and not isfinite(float(value)):
            raise ValueError("event values must be finite or null")
        contiguous = previous is not None and current == previous + timedelta(days=1)
        if value is not None and float(value) >= threshold:
            if active and not contiguous:
                events.append(active)
                active = []
            active.append({**row, "date_obj": current})
        elif active:
            events.append(active)
            active = []
        previous = current
    if active:
        events.append(active)
    output = []
    for event in events:
        if len(event) < min_days:
            continue
        values = [float(r["value"]) for r in event]
        peak = max(range(len(values)), key=values.__getitem__)
        directions = [float(r["wave_direction_dominant"]) for r in event if r.get("wave_direction_dominant") is not None]
        periods = [float(r["wave_period_max"]) for r in event if r.get("wave_period_max") is not None]
        if not all(isfinite(value) for value in periods):
            raise ValueError("event periods must be finite or null")
        direction, concentration, direction_count = circular_mean(directions)
        first = date.fromisoformat(str(event[0]["date"]))
        last = date.fromisoformat(str(event[-1]["date"]))
        output.append({
            "start": first.isoformat(),
            "end": last.isoformat(),
            "duration_days": len(event),
            "peak": values[peak],
            "peak_date": event[peak]["date"],
            "mean": sum(values) / len(values),
            "severity": sum(v - threshold for v in values),
            "sample_count": len(event),
            "dominant_direction_source": direction,
            "directional_resultant": concentration if direction_count else None,
            "direction_sample_count": direction_count,
            "mean_period_source": sum(periods) / len(periods) if periods else None,
            "boundary_censored": (coverage_start is not None and first == coverage_start)
            or (coverage_end is not None and last == coverage_end),
        })
    return output


def quantile(values: Iterable[float], probability: float) -> float | None:
    if not 0 <= probability <= 1:
        raise ValueError("probability must be in [0,1]")
    xs = sorted(float(x) for x in values)
    if not all(isfinite(value) for value in xs):
        raise ValueError("values must be finite")
    if not xs:
        return None
    point = (len(xs) - 1) * probability
    lower = int(point)
    return xs[lower] + (xs[min(lower + 1, len(xs) - 1)] - xs[lower]) * (point - lower)


def wave_summary(
    values: Iterable[float | None],
    *,
    expected_count: int | None = None,
    minimum_coverage: float = 0.8,
) -> dict:
    """Descriptive distribution with explicit sample coverage and reliability."""
    if not 0 <= minimum_coverage <= 1:
        raise ValueError("minimum_coverage must be between 0 and 1")
    xs = sorted(float(value) for value in values if value is not None)
    if not all(isfinite(value) for value in xs):
        raise ValueError("values must be finite")
    count = len(xs)
    if expected_count is not None and expected_count < 0:
        raise ValueError("expected_count cannot be negative")
    if expected_count is not None and count > expected_count:
        raise ValueError("sample count cannot exceed expected_count")
    coverage = count / expected_count if expected_count else None
    reliable = coverage is None or coverage >= minimum_coverage
    mean = sum(xs) / count if count else None
    sample_sd = (
        (sum((value - mean) ** 2 for value in xs) / (count - 1)) ** 0.5
        if count > 1 and mean is not None
        else None
    )
    return {
        "status": "ok" if count and reliable else "insufficient_coverage" if count else "no_data",
        "sample_count": count,
        "expected_count": expected_count,
        "coverage_fraction": coverage,
        "minimum_coverage": minimum_coverage,
        "mean": mean if reliable else None,
        "median": quantile(xs, 0.5) if reliable else None,
        "standard_deviation_sample": sample_sd if reliable else None,
        "minimum": xs[0] if reliable and xs else None,
        "maximum": xs[-1] if reliable and xs else None,
        "quantiles": {
            f"p{p}": quantile(xs, p / 100) if reliable else None
            for p in (10, 25, 75, 90, 95, 99)
        },
    }


def exceedance_probability(values: Iterable[float | None], threshold: float) -> dict:
    """Empirical probability for valid samples meeting or exceeding a threshold."""
    if not isfinite(threshold):
        raise ValueError("threshold must be finite")
    xs = [float(value) for value in values if value is not None]
    if not all(isfinite(value) for value in xs):
        raise ValueError("values must be finite")
    hits = sum(value >= threshold for value in xs)
    return {
        "threshold": float(threshold),
        "comparison": ">=",
        "sample_count": len(xs),
        "exceedance_count": hits,
        "probability": hits / len(xs) if xs else None,
    }


def histogram(values: Iterable[float | None], edges: Sequence[float]) -> dict:
    """Histogram with left-closed bins and a final right-closed bin."""
    if len(edges) < 2 or not all(isfinite(edge) for edge in edges) or any(b <= a for a, b in pairwise(edges)):
        raise ValueError("edges must contain at least two strictly increasing values")
    counts = [0] * (len(edges) - 1)
    outside = 0
    valid = 0
    for raw in values:
        if raw is None:
            continue
        value = float(raw)
        if not isfinite(value):
            raise ValueError("values must be finite")
        valid += 1
        if value < edges[0] or value > edges[-1]:
            outside += 1
        else:
            index = min(len(counts) - 1, next((i for i, edge in enumerate(edges[1:]) if value < edge), len(counts) - 1))
            counts[index] += 1
    return {"edges": list(edges), "counts": counts, "sample_count": valid, "outside_range_count": outside}


def monthly_anomalies(
    rows: Sequence[dict],
    *,
    baseline_start: int,
    baseline_end: int,
    minimum_baseline_samples: int = 10,
    date_key: str = "date",
    value_key: str = "value",
) -> list[dict]:
    """Anomalies from same-calendar-month baseline means; unsupported months stay null."""
    if baseline_start > baseline_end:
        raise ValueError("baseline_start must not exceed baseline_end")
    if minimum_baseline_samples < 1:
        raise ValueError("minimum_baseline_samples must be positive")
    parsed = []
    for row in rows:
        day = date.fromisoformat(str(row[date_key]))
        raw = row.get(value_key)
        value = None if raw is None else float(raw)
        if value is not None and not isfinite(value):
            raise ValueError("values must be finite")
        parsed.append((row, day, value))
    baselines: dict[int, list[float]] = defaultdict(list)
    for _, day, value in parsed:
        if baseline_start <= day.year <= baseline_end and value is not None:
            baselines[day.month].append(value)
    output = []
    for row, day, value in parsed:
        baseline = baselines[day.month]
        supported = len(baseline) >= minimum_baseline_samples
        baseline_mean = sum(baseline) / len(baseline) if supported else None
        output.append({
            "date": day.isoformat(),
            "month": day.month,
            "value": value,
            "baseline_start": baseline_start,
            "baseline_end": baseline_end,
            "baseline_sample_count": len(baseline),
            "baseline_mean": baseline_mean,
            "anomaly": value - baseline_mean if value is not None and baseline_mean is not None else None,
            "status": "ok" if value is not None and baseline_mean is not None else "insufficient_baseline" if value is not None else "missing_value",
        })
    return output


def block_bootstrap_mean_interval(
    values: Sequence[float],
    *,
    block_length: int,
    resamples: int = 2000,
    confidence: float = 0.95,
    seed: int = 0,
) -> dict:
    """Circular moving-block bootstrap interval for a mean time series."""
    xs = [float(value) for value in values]
    if len(xs) < 2 or not all(isfinite(value) for value in xs):
        raise ValueError("at least two finite values are required")
    if not 1 <= block_length <= len(xs):
        raise ValueError("block_length must be between one and the sample count")
    if resamples < 100:
        raise ValueError("resamples must be at least 100")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between zero and one")
    rng = Random(seed)
    n = len(xs)
    means = []
    for _ in range(resamples):
        sample = []
        while len(sample) < n:
            start = rng.randrange(n)
            sample.extend(xs[(start + offset) % n] for offset in range(block_length))
        means.append(sum(sample[:n]) / n)
    alpha = (1 - confidence) / 2
    return {
        "mean": sum(xs) / n,
        "lower": quantile(means, alpha),
        "upper": quantile(means, 1 - alpha),
        "confidence": confidence,
        "method": "circular_moving_block_bootstrap",
        "block_length": block_length,
        "resamples": resamples,
        "seed": seed,
    }
