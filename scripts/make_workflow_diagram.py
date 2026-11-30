import importlib.util
import sys
import unittest
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def load_module(module_name: str, rel_path: str):
    path = ROOT / rel_path
    spec = importlib.util.spec_from_file_location(module_name, str(path))
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


post_mod = load_module("postprocess_04", "src/04_postprocess_et_ndvi.py")
ndvi_mod = load_module("check_ndvi_01", "src/01_check_ndvi.py")


class TestPipelineChecks(unittest.TestCase):
    def test_spatial_match_passes_identical_meta(self):
        ref = {
            "width": 10,
            "height": 8,
            "transform": (500000.0, 30.0, 0.0, 4100000.0, 0.0, -30.0),
            "projection": "EPSG:32638",
        }
        cur = dict(ref)
        post_mod.check_spatial_match(ref, cur, "test_layer")

    def test_spatial_match_fails_on_dimension_or_transform_mismatch(self):
        ref = {
            "width": 10,
            "height": 8,
            "transform": (500000.0, 30.0, 0.0, 4100000.0, 0.0, -30.0),
            "projection": "EPSG:32638",
        }
        bad_dim = dict(ref, width=12)
        with self.assertRaises(ValueError):
            post_mod.check_spatial_match(ref, bad_dim, "bad_dim")

        bad_gt = dict(ref, transform=(500030.0, 30.0, 0.0, 4100000.0, 0.0, -30.0))
        with self.assertRaises(ValueError):
            post_mod.check_spatial_match(ref, bad_gt, "bad_gt")

    def test_spatial_gap_fill_fills_isolated_nan(self):
        arr = np.array(
            [
                [2.0, 4.0, 6.0],
                [4.0, np.nan, 8.0],
                [6.0, 8.0, 10.0],
            ],
            dtype=np.float32,
        )
        filled = post_mod.spatial_gap_fill(arr, radius=1)
        self.assertTrue(np.isfinite(filled[1, 1]))
        self.assertAlmostEqual(float(filled[1, 1]), 6.0, places=4)

    def test_temporal_gap_fill_interpolates_with_two_valid_points(self):
        stack = np.array(
            [
                [[2.0]],
                [[np.nan]],
                [[6.0]],
            ],
            dtype=np.float32,
        )
        dates = [datetime(2019, 5, 1), datetime(2019, 5, 11), datetime(2019, 5, 21)]
        out = post_mod.temporal_gap_fill(stack, dates)
        self.assertAlmostEqual(float(out[1, 0, 0]), 4.0, places=4)

    def test_compute_ndvi_range_and_zero_denominator(self):
        red = np.array([[0.1, 0.0]], dtype=np.float32)
        nir = np.array([[0.5, 0.0]], dtype=np.float32)
        ndvi = ndvi_mod.compute_ndvi(red, nir)
        self.assertAlmostEqual(float(ndvi[0, 0]), (0.5 - 0.1) / (0.5 + 0.1), places=4)
        self.assertTrue(np.isnan(ndvi[0, 1]))


if __name__ == "__main__":
    unittest.main(verbosity=2)