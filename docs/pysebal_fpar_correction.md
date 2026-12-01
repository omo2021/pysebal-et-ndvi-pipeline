# PySEBAL FPAR Bounds Correction

## Background

The PySEBAL vegetation parameter calculation estimates the Fraction of
Photosynthetically Active Radiation absorbed by vegetation (FPAR) using:

    FPAR = -0.161 + 1.257 * NDVI

The original implementation sets FPAR to zero when NDVI is below 0.125.
However, values between NDVI 0.125 and approximately 0.128083 can still
produce negative FPAR values.

Negative FPAR can propagate through APAR and biomass production, resulting
in physically invalid negative biomass values.

## Correction

The following line is applied after the existing NDVI threshold:

    FPAR = np.clip(FPAR, 0.0, 1.0)

This constrains FPAR to its physical range while preserving the original
equation and NDVI threshold.

## Patch

The patch is stored at:

    patches/pysebal_fpar_bounds.patch

Target source file in the external PySEBAL installation:

    SEBAL/pysebal_py3.py

The patch was prepared against the original source version tracked at
commit b4776ff. Apply it from the root of a compatible PySEBAL checkout:

    git apply --check --unidiff-zero /path/to/pysebal_fpar_bounds.patch
    git apply --unidiff-zero /path/to/pysebal_fpar_bounds.patch

Do not apply it a second time if the correction is already present.

## May 24, 2019 validation

Scene:

    LC08_L1TP_168034_20190524_20200828_02_T1

The corrected run used a separate output directory so that the original
results remained unchanged.

| Metric | Original | Corrected |
|---|---:|---:|
| Valid biomass pixels | 5,750,848 | 5,750,848 |
| Negative biomass pixels | 9,471 | 0 |
| Minimum biomass (kg/ha/day) | -1.033551 | 0.0 |
| Mean biomass (kg/ha/day) | 52.295057 | 52.295818 |
| Maximum biomass (kg/ha/day) | 194.007034 | 194.007034 |

Exactly 9,471 pixels changed in the biomass comparison. The mean biomass
difference was approximately 0.000761 kg/ha/day.

These results validate the correction for this scene. Further testing
across other dates, sensors, and study areas is needed before treating
the result as universal.

## Regression tests

The repository includes:

    tests/test_pysebal_fpar_patch.py

Run the complete test suite with:

    python -m unittest discover -s tests -v

The tests check the saved patch and the expected numerical FPAR behaviour.
They do not execute the external PySEBAL model itself.
