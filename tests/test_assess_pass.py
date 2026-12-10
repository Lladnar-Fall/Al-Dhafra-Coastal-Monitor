"""Regression tests for the no-hot-pixel path.

The original failure: `assess_pass` returned early when no pixel reached the
elevated-NDCI threshold, and its result had no `reliability` key. `cmd_report`
reads that key to classify, so a clean pass crashed report generation (and with
it `POST /api/refresh`) with `KeyError: 'reliability'`.

These tests use synthetic arrays only. No network, no imagery, no thresholds
changed.
"""

import argparse
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bloom_watch as bw  # noqa: E402


def synthetic_bands(size=100, red=0.05, green=0.05, nir=0.02):
    shape = (size, size)
    return {
        "blue": np.full(shape, 0.04, dtype="float32"),
        "green": np.full(shape, green, dtype="float32"),
        "red": np.full(shape, red, dtype="float32"),
        "rededge1": np.full(shape, red, dtype="float32"),
        "nir": np.full(shape, nir, dtype="float32"),
        # SCL 6 = water. SCL 0 is nodata and is masked out by indices_from.
        "scl": np.full(shape, 6.0, dtype="float32"),
    }


class NoHotPixelShape(unittest.TestCase):
    def test_result_always_has_reliability(self):
        bands = synthetic_bands()
        ndci = np.zeros((100, 100), dtype="float32")  # nothing >= 0.10
        water = np.ones((100, 100), dtype=bool)

        result = bw.assess_pass(bands, ndci, water)

        self.assertIn("reliability", result)
        self.assertEqual(
            set(result["reliability"]),
            {"dark_water", "broad_field", "smooth_field", "reliable", "reasons"},
        )
        self.assertTrue(result["reliability"]["reliable"])
        self.assertEqual(result["reliability"]["reasons"], [])
        self.assertEqual(result["hot_pixels"], 0)

    def test_clean_pass_is_normal_not_an_alert(self):
        bands = synthetic_bands()
        ndci = np.zeros((100, 100), dtype="float32")
        water = np.ones((100, 100), dtype=bool)

        result = bw.assess_pass(bands, ndci, water)
        status, reason = bw.classify(
            -1.25, result["reliability"], water.sum(), age_days=2,
            require_recent=True,
        )

        self.assertEqual((status, reason), ("normal", "within_normal_range"))

    def test_hot_path_keeps_the_same_reliability_shape(self):
        # A real elevated patch still produces the full flag set: this fix must
        # not change the behaviour when there is something to assess.
        bands = synthetic_bands()
        ndci = np.full((100, 100), -0.2, dtype="float32")
        ndci[40:60, 40:60] = 0.22
        water = np.ones((100, 100), dtype=bool)

        result = bw.assess_pass(bands, ndci, water)

        self.assertEqual(
            set(result["reliability"]),
            {"dark_water", "broad_field", "smooth_field", "reliable", "reasons"},
        )
        self.assertGreater(result["hot_pixels"], 0)


class FakeItem:
    def __init__(self, day, tile="39QZG"):
        self.datetime = datetime(day.year, day.month, day.day, 10, 30)
        self.id = f"S2B_{tile}_20260101_0_L2A"


class ReportGeneration(unittest.TestCase):
    """The original crash, exercised through `cmd_report` end to end."""

    def test_report_with_no_hot_pixels_writes_a_normal_site(self):
        bands = synthetic_bands(size=100)
        args = argparse.Namespace(
            start="2026-12-01",
            end="2026-12-07",
            site=["mirfa"],
            baseline=[],
            as_of="2026-12-06",
            mode="current",
            max_age_days=21,
            max_cloud=20.0,
            res=20,
            out_dir="",
            today="2026-12-06",
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            baseline = {
                "mirfa": {
                    "seasonal_mean": 0.05,
                    "noise_floor_std": 0.04,
                    "passes_used": 10,
                    "passes": [
                        {"date": f"2026-11-{day:02d}", "sigma": None}
                        for day in range(1, 11)
                    ],
                }
            }
            baseline_path = tmp / "baseline.json"
            baseline_path.write_text(json.dumps(baseline))
            args.baseline = [str(baseline_path)]
            args.out_dir = str(tmp / "out")

            with mock.patch.object(bw, "search",
                                   return_value=[FakeItem(datetime(2026, 12, 6).date())]), \
                 mock.patch.object(bw, "band_stack", return_value=bands), \
                 mock.patch.object(bw, "_card_png", return_value=None):
                bw.cmd_report(args)

            report = json.loads((tmp / "out" / "sites.json").read_text())
            site = report["sites"]["mirfa"]

            self.assertEqual(site["status"], "normal")
            self.assertEqual(site["status_reason"], "within_normal_range")
            self.assertEqual(site["diagnostics"]["hot_pixels"], 0)
            self.assertEqual(site["diagnostics"]["reliability"]["reasons"], [])
            self.assertTrue(site["diagnostics"]["reliability"]["reliable"])
            self.assertEqual(site["observed_at"], "2026-12-06")
            # The sigma is computed, not invented: (0.0 - 0.05) / 0.04 = -1.25
            self.assertEqual(site["diagnostics"]["sigma"], -1.25)


if __name__ == "__main__":
    unittest.main()
