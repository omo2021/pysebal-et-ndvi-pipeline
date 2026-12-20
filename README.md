<h1 align="center">PySEBAL ET &amp; NDVI Pipeline</h1>

<p align="center">
  <b>A reproducible Python workflow for mapping actual evapotranspiration, NDVI, crop coefficient and biomass with PySEBAL and Landsat 8, cross-compared with FAO WaPOR v3.</b><br>
  Developed for the Miandoab Irrigation Scheme (Lake Urmia Basin). Every step is a numbered script, and all parameters live in <code>config/config.yaml</code>.
</p>

<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.10-3776AB?logo=python&logoColor=white" alt="Python 3.10"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/Landsat-8%20L1TP-informational" alt="Landsat 8 L1TP">
  <img src="https://img.shields.io/badge/compared%20with-WaPOR%20v3-1B8A8F" alt="Compared with WaPOR v3">
  <a href="https://github.com/omo2021/pysebal-et-ndvi-pipeline/commits/main"><img src="https://img.shields.io/github/last-commit/omo2021/pysebal-et-ndvi-pipeline" alt="Last commit"></a>
</p>

<p align="center">
  <a href="#2-installation--reproducibility"><img src="https://img.shields.io/badge/GET-STARTED-2E7D5B?style=for-the-badge" alt="Get started"></a>
  <a href="#4-pipeline-workflow--repository-structure"><img src="https://img.shields.io/badge/VIEW-WORKFLOW-2F5D8C?style=for-the-badge" alt="View workflow"></a>
  <a href="#5-results--comparison-figures"><img src="https://img.shields.io/badge/SEE-RESULTS-B07A12?style=for-the-badge" alt="See results"></a>
</p>

<p align="center">
  <a href="#6-cross-comparison-with-wapor-v3"><img src="https://img.shields.io/badge/WAPOR-COMPARISON-1B8A8F?style=for-the-badge" alt="WaPOR comparison"></a>
  <a href="#8-author--citation"><img src="https://img.shields.io/badge/HOW_TO-CITE-6B4C9A?style=for-the-badge" alt="How to cite"></a>
</p>

<p align="center">
  <img src="docs/figures/etact_24_may_vs_jul_2019.png" alt="Actual ET Comparison (2019)" width="90%">
</p>

- **Scene-aware inputs:** Aligns Landsat 8 (`168034`), SRTM DEM, scene-interpolated GLDAS meteorology, and SoilGrids/hydraulic layers (`wcsat`, `wcres`, `wcpf2`, `wcpf4.2`) onto a 30 m `WGS 84 / UTM zone 38N` grid.
- **Scientifically grounded composites:** Summarizes available scenes (`2019-05-24` / DOY 144 and `2019-07-27` / DOY 208) and multi-scene means without multiplying sparse dates by 365.
- **Spatial & `NoData` auditing:** Enforces strict grid metadata matching and tracks pre/post `NoData` percentages and filled-pixel counts (`*_filled_pixels_count.tif`).
- **300 DPI diagnostic maps:** Generates comparison figures with coordinate grids, scale bars, North arrows, study area/source subtitles, and interpretation notes.
- **Cross-comparison with WaPOR v3:** Compares PySEBAL `ETact_24` with the FAO WaPOR v3 L1 AETI product on the WaPOR grid (Section 6).

## 1. Project Overview & Study Area

The pipeline supports agricultural water and vegetation monitoring across the **Miandoab Irrigation Scheme** in the **Lake Urmia Basin**, covered by Landsat 8 path/row `168034` (`WGS 84 / UTM zone 38N`, 30 m). In the Lake Urmia Basin, irrigation demand, crop growth stages, and surface water availability strongly shape seasonal evapotranspiration and vegetation dynamics. Comparing available scenes from late spring (`2019-05-24`, DOY 144) and mid-summer (`2019-07-27`, DOY 208) highlights shifts between active early-season/irrigated growth and summer crop or moisture variation.

## 2. Installation & Reproducibility

1. Create and activate an isolated Conda environment (`pysebal_env`) on Windows and install geospatial packages via `conda-forge`:
   - `conda create -n pysebal_env python=3.10 -c conda-forge -y`
   - `conda activate pysebal_env`
   - `conda install -c conda-forge gdal rasterio numpy pyproj openpyxl pyyaml matplotlib -y`
2. Install the remaining packages, including those used for the WaPOR comparison:
   - `conda install -c conda-forge scipy pandas requests --freeze-installed -y`
   - `pip install wapordl --no-deps` (installed without dependencies so pip does not replace the conda GDAL stack)
3. Configure external PySEBAL and input directories using `config/config.yaml` or environment variables (`PYSEBAL_DIR`, `PYSEBAL_INPUT_DIR`) rather than machine-specific paths (`C:/Users/PC/...`). On Windows, ensure `<env>\Library\bin` precedes external GIS tools (such as QGIS) on `PATH` and DLL search paths. The WaPOR scripts (`scripts/download_wapor.py` and `src/06_validate_wapor.py`) additionally remove QGIS/OSGeo4W entries from `PATH` at start-up, because older QGIS GDAL/GEOS DLLs can cause `DLL load failed` errors when importing `rasterio`.
4. Generate the workflow diagram and run the unit tests:
   - `python scripts/make_workflow_diagram.py`
   - `python -m unittest discover -s tests -v`

## 3. Input Data & Sources

| Input Dataset | Role in Pipeline | Spatial / Temporal Details | Source |
| :--- | :--- | :--- | :--- |
| **Landsat 8 Collection 2 Level-1 (`L1TP`)** | Surface reflectance, `NDVI`, thermal bands, and PySEBAL energy balance (`ETact_24`, `kc`, `Biomass_production`) | Path/row `168034`, 30 m (`2019-05-24` / DOY 144 & `2019-07-27` / DOY 208) | USGS EarthExplorer / NASA Earthdata |
| **SRTM Digital Elevation Model (`srtm_30m.tif`)** | Elevation, slope/aspect, and terrain radiation/lapse-rate adjustments | ~30 m resolution, aligned to `WGS 84 / UTM zone 38N` | NASA SRTM / USGS EarthExplorer |
| **GLDAS Noah Land Surface Model** | Instantaneous and 24-hour air temperature (`Tair`), relative humidity (`Rh`), wind speed (`Wind`), and incoming shortwave radiation (`SWdown`) | 3-hourly / daily meteorological inputs interpolated per scene and warped to 30 m UTM Zone 38N | NASA GES DISC (`GLDAS_NOAH025_3H`) |
| **Soil Moisture & Hydraulic Rasters** | Saturated (`wcsat`), residual (`wcres`), field capacity (`wcpf2`), and wilting point (`wcpf4.2`) layers for root-zone and biomass modules | Gap-filled and aligned to the reference grid for PySEBAL soil/biomass modules | SoilGrids / derived soil hydraulic rasters |
| **WaPOR v3 L1 AETI (dekadal)** | Independent benchmark for the `ETact_24` cross-comparison (Section 6) | ~250 m, mean daily AETI (`mm/day`) per dekad; dekad 3 of May and July 2019 | FAO WaPOR v3 (downloaded with `wapordl`) |

## 4. Pipeline Workflow & Repository Structure

![PySEBAL Pipeline Workflow](docs/figures/pipeline_workflow.png)

- `config/config.yaml` — Study area name (`Miandoab Irrigation Scheme, Lake Urmia Basin`), paths, plotting settings, and WaPOR comparison settings.
- `src/01_check_ndvi.py` — Reads Red and NIR rasters to verify geospatial properties, apply optional QA masking, compute `NDVI`, and audit output extremes.
- `src/02_align_inputs.py` — Warps and resamples coarse GLDAS meteorological and soil moisture/hydraulic rasters into `data/processed/aligned/` on the target projected grid (`WGS 84 / UTM zone 38N`).
- `src/03_prepare_pysebal_run.py` — Generates `data/processed/pysebal_run.xlsx` from `config/config.yaml` and runs PySEBAL (`python src\03_prepare_pysebal_run.py --run`) to produce scene outputs under `data/outputs/` (ignored by Git).
- `src/04_postprocess_et_ndvi.py` — Checks spatial alignment (`width`, `height`, `GeoTransform`, and projection), reports pre/post `NoData` percentages and filled pixel counts (`*_filled_pixels_count.tif`), applies temporal interpolation (where at least two valid observations exist) and spatial neighborhood gap-filling, and exports available-scene composites and `data/outputs/postprocessed/postprocessing_summary.csv`.
- `src/05_plot_comparison.py` — Generates 300 DPI comparison figures in `docs/figures/` with coordinate grids, scale bars, North arrows, study area/source subtitles, and interpretation notes.
- `scripts/download_wapor.py` — Downloads the WaPOR v3 L1 AETI dekad covering each scene date (via `wapordl`), clipped to the PySEBAL extent, into `data/external/wapor/` (ignored by Git).
- `src/06_validate_wapor.py` — Averages PySEBAL `ETact_24` onto the WaPOR grid and computes bias, MAE, RMSE, r and R², with comparison figures and `data/outputs/validation/wapor_metrics.csv`.
- `scripts/make_workflow_diagram.py` — Generates `docs/figures/pipeline_workflow.png`.
- `tests/test_pipeline_checks.py` — Unit tests covering spatial metadata checks, spatial/temporal gap-filling, and NDVI calculation.

## 5. Results & Comparison Figures

Current outputs are derived from the available 2019 scenes (`2019-05-24` and `2019-07-27`). In the latest post-processing run, `raw_nan` was `0.91%` for `ETact_24`, `kc`, and `Biomass_production` (reduced to `0.00%` `post_nan` after spatial gap-filling of `158,948` pixels) and `0.00%` for `NDVI`.

| Variable | Period / Composite | Min | Mean | Max |
| :--- | :--- | :--- | :--- | :--- |
| `ETact_24` (`mm/day`) | `2019-05` / `2019-MAM` (available scene) | `0.0000` | `2.4318` | `11.8210` |
| `ETact_24` (`mm/day`) | `2019-07` / `2019-JJA` (available scene) | `0.0000` | `2.0250` | `12.0659` |
| `ETact_24` (`mm/day`) | `2019` Mean of available scenes | `0.0000` | `2.2962` | `11.5284` |
| `NDVI` | `2019-05` / `2019-MAM` (available scene) | `-0.4769` | `0.3256` | `0.8051` |
| `NDVI` | `2019-07` / `2019-JJA` (available scene) | `-0.6415` | `0.2260` | `0.8537` |
| `NDVI` | `2019` Mean of available scenes | `-0.4628` | `0.2924` | `0.8099` |
| `kc` | `2019-05` / `2019-MAM` (available scene) | `0.0000` | `0.3341` | `1.8547` |
| `kc` | `2019-07` / `2019-JJA` (available scene) | `0.0000` | `0.2827` | `1.7950` |
| `kc` | `2019` Mean of available scenes | `0.0000` | `0.3170` | `1.7767` |
| `Biomass_production` (`kg/ha/day`) | `2019-05` / `2019-MAM` (available scene) | `-1.0296` | `52.1406` | `193.9844` |
| `Biomass_production` (`kg/ha/day`) | `2019-07` / `2019-JJA` (available scene) | `-1.0715` | `33.0789` | `227.9762` |
| `Biomass_production` (`kg/ha/day`) | `2019` Mean of available scenes | `-0.9402` | `45.7867` | `196.8079` |

![NDVI Comparison (2019)](docs/figures/ndvi_may_vs_jul_2019.png)
![Crop Coefficient kc Comparison (2019)](docs/figures/kc_may_vs_jul_2019.png)
![Daily Biomass Production Comparison (2019)](docs/figures/biomass_production_may_vs_jul_2019.png)

## 6. Cross-Comparison with WaPOR v3

PySEBAL `ETact_24` (30 m) was averaged onto the WaPOR v3 L1 AETI grid (~250 m) and compared cell by cell with the dekadal product covering each scene date (dekad 3 of May and July 2019). Only WaPOR cells with at least 80 % valid PySEBAL pixels were used. No land-cover mask has been applied yet.

| Scene | N cells | WaPOR mean | PySEBAL mean | Bias | MAE | RMSE | r | R² |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019-05-24 | 61,115 | 2.67 | 2.43 | −0.24 (−9.0 %) | 1.32 | 1.73 | 0.49 | 0.24 |
| 2019-07-27 | 60,782 | 2.17 | 2.03 | −0.14 (−6.5 %) | 1.02 | 1.31 | 0.80 | 0.65 |

Units are mm/day. Bias = PySEBAL − WaPOR.

![PySEBAL vs WaPOR, 24 May 2019](docs/figures/validation_wapor_2019-05-24.png)
![PySEBAL vs WaPOR, 27 Jul 2019](docs/figures/validation_wapor_2019-07-27.png)

**Reproduce:**

```bash
python scripts/download_wapor.py
python src/06_validate_wapor.py
```

**Interpretation and caveats:** Mean agreement is within about 10 %, and pixel-level agreement is moderate in May and stronger in July. WaPOR is itself a modelled product (ETLook), not ground truth. A dekadal average is compared with a single-day snapshot, only two scenes are available, and neighbouring cells are spatially autocorrelated, so these statistics are indicative.

## 7. Limitations & Next Steps

- **Sparse temporal coverage:** Only two dates (`2019-05-24` and `2019-07-27`) are currently processed; `MAM` and `JJA` entries reflect available scenes rather than full-season totals, and multi-day/annual water accumulation requires denser time series and formal temporal integration.
- **Gap-filling & boundary pixels:** Neighborhood gap-filling smooths local gaps and can affect field edges or non-cropland/water pixels; slightly negative `Biomass_production` values (around `-1.07 kg/ha/day`) and high `ETact_24` / `kc` extremes should be masked against agricultural/valid-pixel masks before agronomic interpretation.
- **Validation scope:** A first cross-comparison against WaPOR v3 is included (Section 6), but it covers only two scenes, uses no land-cover mask, and WaPOR is itself modelled. Next steps are a cropland mask, more scenes across the growing season, and comparison with ground-based observations if available.

## 8. Author & Citation

- **Author:** Omar Mohamed ([@omo2021](https://github.com/omo2021))
- **License:** MIT (see [`LICENSE`](LICENSE))

```bibtex
@software{mohamed_2026_pysebal_et_ndvi_pipeline,
  author  = {Mohamed, Omar},
  title   = {PySEBAL Evapotranspiration and NDVI Pipeline},
  year    = {2026},
  version = {1.0.0},
  url     = {https://github.com/omo2021/pysebal-et-ndvi-pipeline}
}
```