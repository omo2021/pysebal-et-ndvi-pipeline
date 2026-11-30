# PySEBAL ET & NDVI Pipeline

A Python workflow using **PySEBAL**, **Landsat 8**, **SRTM DEM**, **GLDAS Noah** meteorology, and **SoilGrids** / soil hydraulic rasters to compute **Actual Evapotranspiration (`ETact_24`)**, **NDVI**, **Crop Coefficient (`kc`)**, and **Daily Biomass Production** (`Biomass_production`), with spatial alignment, gap diagnostics, and multi-scene comparison outputs.

![Actual ET Comparison (2019)](docs/figures/etact_24_may_vs_jul_2019.png)

## 1. Project Overview & Study Area
The pipeline supports agricultural water and vegetation monitoring across the **Miandoab Irrigation Scheme** in the **Lake Urmia Basin**, covered by Landsat 8 path/row `168034` (`WGS 84 / UTM zone 38N`, 30 m). In the Lake Urmia Basin, irrigation demand, crop growth stages, and surface water availability strongly shape seasonal evapotranspiration and vegetation dynamics. Comparing available scenes from late spring (`2019-05-24`, DOY 144) and mid-summer (`2019-07-27`, DOY 208) highlights shifts between active early-season/irrigated growth and summer crop or moisture variation.

## 2. Installation & Reproducibility
1. Create and activate an isolated Conda environment (such as `pysebal_env`) on Windows and install geospatial dependencies via `conda-forge`:
   ```bat
   conda create -n pysebal_env python=3.10 -c conda-forge -y
   conda activate pysebal_env
   conda install -c conda-forge gdal rasterio numpy pyproj openpyxl pyyaml matplotlib -y