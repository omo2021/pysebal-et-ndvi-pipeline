
import importlib.util
import sys
import unittest
from datetime import datetime
from pathlib import Path

import numpy as np
from osgeo import osr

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

def create_wkt(epsg: int) -> str:
    srs = osr.SpatialReference()
    result = srs.ImportFromEPSG(epsg)
    if result != 0:
        raise RuntimeError(f"Could not load EPSG:{epsg}")
    return srs.ExportToWkt()


class TestPipelineChecks(unittest.TestCase):

    def setUp(self):
        self.ref = {
            "width": 10,
            "height": 8,
            "transform": (500000.0, 30.0, 0.0, 4100000.0, 0.0, -30.0),
            "projection": create_wkt(32638),
        }

    # Spatial validation tests

    def test_spatial_match_accepts_matching_rasters(self):
        post_mod.check_spatial_match(
            self.ref, dict(self.ref), "matching_raster"
        )

    def test_spatial_match_rejects_dimension_mismatch(self):
        bad = dict(self.ref, width=12)

        with self.assertRaisesRegex(ValueError, "Dimension mismatch"):
            post_mod.check_spatial_match(self.ref, bad, "bad_dimensions")

    def test_spatial_match_rejects_transform_mismatch(self):
        bad = dict(
            self.ref,
            transform=(500010.0, 30.0, 0.0, 4100000.0, 0.0, -30.0),
        )

        with self.assertRaisesRegex(ValueError, "GeoTransform mismatch"):
            post_mod.check_spatial_match(self.ref, bad, "bad_transform")

    def test_spatial_match_rejects_crs_mismatch(self):
        bad = dict(self.ref, projection=create_wkt(4326))

        with self.assertRaisesRegex(ValueError, "CRS mismatch"):
            post_mod.check_spatial_match(self.ref, bad, "bad_crs")

    def test_spatial_match_rejects_missing_crs(self):
        bad = dict(self.ref, projection="")

        with self.assertRaisesRegex(ValueError, "Missing CRS"):
            post_mod.check_spatial_match(self.ref, bad, "missing_crs")

    # Gap-filling tests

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
        stack = np.array(
            [[[2.0]], [[np.nan]], [[6.0]]],
            dtype=np.float32,
        )

        dates = [
            datetime(2019, 5, 1),
            datetime(2019, 5, 11),
            datetime(2019, 5, 21),
        ]

        out = post_mod.temporal_gap_fill(stack, dates)

        self.assertAlmostEqual(float(out[1, 0, 0]), 4.0, places=4)

    def test_temporal_gap_fill_preserves_single_observation(self):
        stack = np.array([[[np.nan]], [[5.0]]], dtype=np.float32)

        dates = [
            datetime(2019, 5, 1),
            datetime(2019, 5, 11),
        ]

        out = post_mod.temporal_gap_fill(stack, dates)

        self.assertTrue(np.isnan(out[0, 0, 0]))
        self.assertEqual(float(out[1, 0, 0]), 5.0)


class TestNDVI(unittest.TestCase):

    def test_compute_ndvi_valid_values(self):
        red = np.array([[0.1, 0.2]], dtype=np.float32)
        nir = np.array([[0.5, 0.6]], dtype=np.float32)

        ndvi = ndvi_mod.compute_ndvi(red, nir)

        self.assertAlmostEqual(
            float(ndvi[0, 0]), (0.5 - 0.1) / (0.5 + 0.1), places=5
        )
        self.assertAlmostEqual(
            float(ndvi[0, 1]), (0.6 - 0.2) / (0.6 + 0.2), places=5
        )

    def test_compute_ndvi_zero_denominator(self):
        red = np.array([[0.0]], dtype=np.float32)
        nir = np.array([[0.0]], dtype=np.float32)

        ndvi = ndvi_mod.compute_ndvi(red, nir)

        self.assertTrue(np.isnan(ndvi[0, 0]))

    def test_compute_ndvi_nan_input(self):
        red = np.array([[0.1, np.nan]], dtype=np.float32)
        nir = np.array([[0.5, 0.6]], dtype=np.float32)

        ndvi = ndvi_mod.compute_ndvi(red, nir)

        self.assertTrue(np.isfinite(ndvi[0, 0]))
        self.assertTrue(np.isnan(ndvi[0, 1]))

    def test_compute_ndvi_out_of_range(self):
        red = np.array([[-0.2]], dtype=np.float32)
        nir = np.array([[0.1]], dtype=np.float32)

        ndvi = ndvi_mod.compute_ndvi(red, nir)

        self.assertTrue(np.isnan(ndvi[0, 0]))

if __name__ == "__main__":
    unittest.main(verbosity=2)
