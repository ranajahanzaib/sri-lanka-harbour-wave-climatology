import unittest
from datetime import UTC, date, datetime

from scripts.science import (
    block_bootstrap_mean_interval,
    circular_difference,
    circular_mean,
    detect_daily_events,
    directional_components,
    exceedance_probability,
    histogram,
    interpolate_direction,
    local_day,
    monthly_anomalies,
    nearest_ocean_cell,
    quantile,
    season_for_date,
    select_snapshots,
    wave_summary,
)


class DirectionTests(unittest.TestCase):
    def test_mean_wraps_at_north(self):
        mean, resultant, count = circular_mean([359, 1])
        self.assertTrue(mean < 1 or mean > 359)
        self.assertGreater(resultant, .99)
        self.assertEqual(count, 2)

    def test_opposed_directions_are_unreliable(self):
        mean, resultant, _ = circular_mean([90, 270])
        self.assertIsNone(mean)
        self.assertLess(resultant, .05)

    def test_from_convention_reverses_to_propagation(self):
        east, north = directional_components(0, convention="from")
        self.assertAlmostEqual(east, 0, places=10)
        self.assertAlmostEqual(north, -1, places=10)

    def test_circular_difference(self):
        self.assertEqual(circular_difference(1, 359), 2)
        self.assertEqual(circular_difference(359, 1), -2)

    def test_interpolation_crosses_zero(self):
        self.assertLess(min(interpolate_direction(359, 1, .5), 360 - interpolate_direction(359, 1, .5)), 1e-6)

    def test_direction_functions_reject_nonfinite_inputs(self):
        with self.assertRaises(ValueError):
            circular_mean([float("nan")])
        with self.assertRaises(ValueError):
            interpolate_direction(0, 90, 1.1)
        with self.assertRaises(ValueError):
            directional_components(float("inf"), convention="from")


class TemporalTests(unittest.TestCase):
    def test_snapshot_selection_is_one_per_valid_day(self):
        rows = [
            {"site_id": "a", "model": "m", "date_local": "2026-10-10", "snapshot_id": "2026-10-08"},
            {"site_id": "a", "model": "m", "date_local": "2026-10-10", "snapshot_id": "2026-10-09"},
            {"site_id": "a", "model": "m", "date_local": "2026-10-10", "snapshot_id": "2026-10-10"},
        ]
        self.assertEqual(select_snapshots(rows, "latest")[0]["snapshot_id"], "2026-10-10")
        self.assertEqual(select_snapshots(rows, "earliest")[0]["snapshot_id"], "2026-10-08")
        self.assertEqual(select_snapshots(rows, "same-day")[0]["snapshot_id"], "2026-10-10")
        self.assertEqual(select_snapshots(rows, "fixed-lead", lead_day=2)[0]["snapshot_id"], "2026-10-08")

    def test_as_issued_needs_issuance_timestamps(self):
        with self.assertRaises(ValueError):
            select_snapshots([], "as-issued")

    def test_season_year_assigns_december_forward(self):
        self.assertEqual(season_for_date(date(2025, 12, 15)), ("Northeast monsoon", 2025))
        self.assertEqual(season_for_date(date(2026, 1, 15)), ("Northeast monsoon", 2025))

    def test_local_day_conversion(self):
        t = datetime(2025, 12, 31, 20, tzinfo=UTC)
        self.assertEqual(local_day(t), date(2026, 1, 1))


class SpatialAndEventsTests(unittest.TestCase):
    def test_nearest_valid_ocean_cell_skips_land(self):
        index, km = nearest_ocean_cell((80, 7), [(80, 7), (80.1, 7)], [False, True], 30)
        self.assertEqual(index, 1)
        self.assertGreater(km, 0)

    def test_invalid_harbour_coordinate_fails(self):
        with self.assertRaises(ValueError):
            nearest_ocean_cell((200, 7), [(80, 7)], [True], 10)

    def test_invalid_valid_ocean_grid_coordinate_fails(self):
        with self.assertRaises(ValueError):
            nearest_ocean_cell((80, 7), [(float("nan"), 7)], [True], 10)

    def test_missing_day_splits_extreme_events(self):
        rows = [{"date": "2025-01-01", "value": 3}, {"date": "2025-01-02", "value": 4}, {"date": "2025-01-04", "value": 5}]
        events = detect_daily_events(rows, threshold=2, min_days=1)
        self.assertEqual([e["duration_days"] for e in events], [2, 1])
        self.assertEqual(events[0]["severity"], 3)

    def test_missing_value_splits_event(self):
        rows = [{"date": f"2025-01-0{i}", "value": v} for i, v in [(1, 3), (2, None), (3, 3)]]
        self.assertEqual(len(detect_daily_events(rows, 2)), 2)

    def test_event_contains_direction_and_boundary_censoring(self):
        rows = [
            {"date": "2025-01-01", "value": 3, "wave_direction_dominant": 359, "wave_period_max": 6},
            {"date": "2025-01-02", "value": 4, "wave_direction_dominant": 1, "wave_period_max": 8},
        ]
        event = detect_daily_events(rows, 2, coverage_start=date(2025, 1, 1), coverage_end=date(2025, 1, 2))[0]
        self.assertAlmostEqual(event["dominant_direction_source"], 0)
        self.assertAlmostEqual(event["mean_period_source"], 7)
        self.assertTrue(event["boundary_censored"])


class CoverageAndDistributionTests(unittest.TestCase):
    def test_summary_suppresses_statistics_below_coverage(self):
        result = wave_summary([1, 2, None], expected_count=10, minimum_coverage=.8)
        self.assertEqual(result["status"], "insufficient_coverage")
        self.assertEqual(result["sample_count"], 2)
        self.assertIsNone(result["quantiles"]["p95"])

    def test_summary_reports_percentiles_and_sample_deviation(self):
        result = wave_summary([1, 2, 3, 4], expected_count=4)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["median"], 2.5)
        self.assertAlmostEqual(result["standard_deviation_sample"], (5 / 3) ** .5)

    def test_exceedance_includes_threshold_and_ignores_missing(self):
        result = exceedance_probability([1, 2, 3, None], 2)
        self.assertEqual(result["exceedance_count"], 2)
        self.assertEqual(result["probability"], 2 / 3)

    def test_histogram_includes_rightmost_edge(self):
        result = histogram([0, 1, 2, 3, None], [0, 1, 2, 3])
        self.assertEqual(result["counts"], [1, 1, 2])
        self.assertEqual(result["sample_count"], 4)

    def test_monthly_anomaly_requires_sufficient_baseline(self):
        rows = [
            {"date": "2020-01-01", "value": 1},
            {"date": "2021-01-01", "value": 3},
            {"date": "2022-01-01", "value": 4},
        ]
        result = monthly_anomalies(rows, baseline_start=2020, baseline_end=2021, minimum_baseline_samples=2)
        self.assertEqual(result[-1]["anomaly"], 2)
        unsupported = monthly_anomalies(rows, baseline_start=2020, baseline_end=2020, minimum_baseline_samples=2)
        self.assertEqual(unsupported[-1]["status"], "insufficient_baseline")
        self.assertIsNone(unsupported[-1]["anomaly"])

    def test_block_bootstrap_is_reproducible_and_ordered(self):
        result = block_bootstrap_mean_interval([1, 2, 3, 4, 5, 6], block_length=2, resamples=200, seed=7)
        repeat = block_bootstrap_mean_interval([1, 2, 3, 4, 5, 6], block_length=2, resamples=200, seed=7)
        self.assertEqual(result, repeat)
        self.assertLessEqual(result["lower"], result["mean"])
        self.assertGreaterEqual(result["upper"], result["mean"])

    def test_summary_rejects_more_samples_than_expected(self):
        with self.assertRaises(ValueError):
            wave_summary([1, 2], expected_count=1)

    def test_empty_quantile_still_validates_probability(self):
        with self.assertRaises(ValueError):
            quantile([], 1.2)


if __name__ == "__main__":
    unittest.main()
