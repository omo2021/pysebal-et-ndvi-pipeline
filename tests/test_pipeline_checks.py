import importlib.util
import sys
import unittest
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def load_mod(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, str(ROOT / rel))
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


post_mod = load_mod("post_04", "src/04_postprocess_et_ndvi.py")
ndvi_mod = load_mod("ndvi_01", "src/01_check_ndvi.py")


class TestPipelineChecks(unittest.TestCase):
    def test_spatial_match(self):
        ref = {
            "width": 10,
            "height": 8,
            "transform": (500000.0, 30.0, 0.0, 4100000.0, 0.0, -30.0),
            "projection": "EPSG:32638",
        }
        post_mod.check_spatial_match(ref, dict(ref), "ok")
        with self.assertRaises(ValueError):
            post_mod.check_spatial_match(ref, dict(ref, width=12), "bad_w")

    def test_spatial_gap_fill(self):
        arr = np.array(
            [
                [2.0, 4.0, 6.0],
                [4.0, np.nan, 8.0],
                [6.0, 8.0, 10.0],
            ],
            dtype=np.float32,
        )
        out = post_mod.spatial_gap_fill(arr, radius=1)
        self.assertAlmostEqual(float(out[1, 1]), 6.0, places=4)

    def test_temporal_gap_fill(self):
        stack = np.array([[[2.0]], [[np.nan]], [[6.0]]], dtype=np.float32)
        dates = [datetime(2019, 5, 1), datetime(2019, 5, 11), datetime(2019, 5, 21)]
        out = post_mod.temporal_gap_fill(stack, dates)
        self.assertAlmostEqual(float(out[1, 0, 0]), 4.0, places=4)

    def test_compute_ndvi(self):
        ndvi = ndvi_mod.compute_ndvi(
            np.array([[0.1, 0.0]], dtype=np.float32),
            np.array([[0.5, 0.0]], dtype=np.float32),
        )
        self.assertAlmostEqual(float(ndvi[0, 0]), (0.5 - 0.1) / (0.5 + 0.1), places=4)
        self.assertTrue(np.isnan(ndvi[0, 1]))


if __name__ == "__main__":
    unittest.main(verbosity=2)