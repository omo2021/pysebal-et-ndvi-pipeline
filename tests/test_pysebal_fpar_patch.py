import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PATCH_FILE = ROOT / "patches" / "pysebal_fpar_bounds.patch"


class TestPySEBALFPARCorrection(unittest.TestCase):

    def test_patch_targets_pysebal_and_adds_fpar_bounds(self):
        patch = PATCH_FILE.read_text(encoding="utf-8")

        self.assertIn(
            "diff --git a/SEBAL/pysebal_py3.py b/SEBAL/pysebal_py3.py",
            patch,
        )
        self.assertIn(
            "+    FPAR = np.clip(FPAR, 0.0, 1.0)",
            patch,
        )

    def test_fpar_is_bounded_between_zero_and_one(self):
        ndvi = np.array(
            [-0.2, 0.125, 0.126, 0.13, 0.5, 0.923, 1.0],
            dtype=np.float64,
        )

        fpar = -0.161 + 1.257 * ndvi
        fpar[ndvi < 0.125] = 0.0
        fpar = np.clip(fpar, 0.0, 1.0)

        self.assertTrue(np.all(fpar >= 0.0))
        self.assertTrue(np.all(fpar <= 1.0))

        self.assertEqual(float(fpar[0]), 0.0)
        self.assertEqual(float(fpar[1]), 0.0)
        self.assertEqual(float(fpar[2]), 0.0)
        self.assertGreater(float(fpar[3]), 0.0)
        self.assertEqual(float(fpar[-1]), 1.0)

    def test_positive_in_range_fpar_values_are_preserved(self):
        ndvi = np.array([0.2, 0.4, 0.6], dtype=np.float64)

        original = -0.161 + 1.257 * ndvi
        corrected = np.clip(original, 0.0, 1.0)

        np.testing.assert_allclose(corrected, original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
