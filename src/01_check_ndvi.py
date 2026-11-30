import argparse
import os
import sys
from pathlib import Path

ENV_BIN = Path(sys.prefix) / "Library" / "bin"
if os.name == "nt" and ENV_BIN.exists():
    os.environ["PATH"] = f"{ENV_BIN};{os.environ.get('PATH', '')}"
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(ENV_BIN))

import numpy as np
import yaml
from osgeo import gdal

gdal.UseExceptions()


def load_config(cfg_path: Path) -> dict:
    return yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {} if cfg_path.exists() else {}


def read_band(path: Path, qa_path: Path | None = None):
    ds = gdal.Open(str(path), gdal.GA_ReadOnly)
    if ds is None:
        raise RuntimeError(f"Unable to open raster: {path}")
    band = ds.GetRasterBand(1)
    nd = band.GetNoDataValue()
    arr = band.ReadAsArray().astype(np.float32)

    valid = np.isfinite(arr)
    if nd is not None:
        valid &= ~np.isclose(arr, float(nd))

    if qa_path is not None and qa_path.exists():
        qa_ds = gdal.Open(str(qa_path), gdal.GA_ReadOnly)
        if qa_ds is not None:
            qa_arr = qa_ds.GetRasterBand(1).ReadAsArray()
            if qa_arr.shape == arr.shape:
                # Exclude zero/fill QA pixels and common cloud/shadow/snow bit flags when present
                cloud_mask = (qa_arr == 0) | ((qa_arr & ((1 << 1) | (1 << 2) | (1 << 3) | (1 << 4) | (1 << 5))) != 0)
                valid &= ~cloud_mask
            qa_ds = None

    arr[~valid] = np.nan
    meta = {
        "width": ds.RasterXSize,
        "height": ds.RasterYSize,
        "transform": ds.GetGeoTransform(),
        "crs": ds.GetProjectionWkt() if hasattr(ds, "GetProjectionWkt") else ds.GetProjection(),
    }
    ds = None
    return arr, meta


def verify_band_alignment(red_meta: dict, nir_meta: dict):
    if (red_meta["width"], red_meta["height"]) != (nir_meta["width"], nir_meta["height"]):
        raise ValueError(
            f"Red/NIR dimension mismatch: {(red_meta['width'], red_meta['height'])} vs {(nir_meta['width'], nir_meta['height'])}"
        )
    for idx, (r_val, n_val) in enumerate(zip(red_meta["transform"], nir_meta["transform"])):
        if not np.isclose(r_val, n_val, atol=1e-5):
            raise ValueError(f"Red/NIR GeoTransform mismatch at index {idx}: {r_val} vs {n_val}")
    if red_meta["crs"] and nir_meta["crs"] and red_meta["crs"] != nir_meta["crs"]:
        raise ValueError("Red/NIR CRS mismatch")


def compute_ndvi(red: np.ndarray, nir: np.ndarray) -> np.ndarray:
    denom = nir + red
    ndvi = np.full(red.shape, np.nan, dtype=np.float32)
    ok = np.isfinite(red) & np.isfinite(nir) & (np.abs(denom) > 1e-6)
    ndvi[ok] = (nir[ok] - red[ok]) / denom[ok]
    # Physically valid NDVI bounds are [-1.0, 1.0]; flag out-of-range values as NaN
    ndvi[(ndvi < -1.0) | (ndvi > 1.0)] = np.nan
    return ndvi


def audit_output_extremes(outputs_dir: Path):
    if not outputs_dir.exists():
        return
    for tif in sorted(outputs_dir.rglob("*.tif")):
        if "postprocessed" in tif.parts:
            continue
        name = tif.name.lower()
        if "biomass_production" in name or "etact_24" in name:
            ds = gdal.Open(str(tif), gdal.GA_ReadOnly)
            if ds is None:
                continue
            b = ds.GetRasterBand(1)
            nd = b.GetNoDataValue()
            arr = b.ReadAsArray().astype(np.float32)
            ds = None
            mask = np.isfinite(arr) & (~np.isclose(arr, float(nd)) if nd is not None else True)
            vals = arr[mask]
            if vals.size == 0:
                continue
            if "biomass_production" in name:
                neg_cnt = int(np.sum(vals < 0.0))
                print(f"[AUDIT] {tif.name}: min={vals.min():.4f}, max={vals.max():.4f}, negative_pixels={neg_cnt}")
            if "etact_24" in name:
                high_cnt = int(np.sum(vals > 10.0))
                print(f"[AUDIT] {tif.name}: min={vals.min():.4f}, max={vals.max():.4f}, et_gt_10mm_pixels={high_cnt}")


def main():
    parser = argparse.ArgumentParser(description="Verify Red/NIR alignment, apply optional QA mask, compute NDVI, and audit ET/Biomass extremes.")
    parser.add_argument("--config", default="config/config.yaml")
    parser.add_argument("--red", required=False)
    parser.add_argument("--nir", required=False)
    parser.add_argument("--qa", required=False)
    parser.add_argument("--out", default="data/processed/ndvi_check.tif")
    args = parser.parse_args()

    cfg = load_config(Path(args.config))
    outputs_dir = Path(cfg.get("paths", {}).get("outputs", "data/outputs"))
    audit_output_extremes(outputs_dir)

    if args.red and args.nir:
        red, r_meta = read_band(Path(args.red), Path(args.qa) if args.qa else None)
        nir, n_meta = read_band(Path(args.nir), Path(args.qa) if args.qa else None)
        verify_band_alignment(r_meta, n_meta)
        ndvi = compute_ndvi(red, nir)

        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        ds = gdal.GetDriverByName("GTiff").Create(
            str(out_path),
            r_meta["width"],
            r_meta["height"],
            1,
            gdal.GDT_Float32,
            options=["COMPRESS=LZW", "TILED=YES"],
        )
        ds.SetGeoTransform(r_meta["transform"])
        if r_meta["crs"]:
            ds.SetProjection(r_meta["crs"])
        band = ds.GetRasterBand(1)
        band.WriteArray(np.where(np.isfinite(ndvi), ndvi, -9999.0).astype(np.float32))
        band.SetNoDataValue(-9999.0)
        band.FlushCache()
        ds = None

        valid_ndvi = ndvi[np.isfinite(ndvi)]
        print(
            f"[NDVI] Saved {out_path} | min={valid_ndvi.min():.4f}, mean={valid_ndvi.mean():.4f}, "
            f"max={valid_ndvi.max():.4f}, valid_px={valid_ndvi.size}"
        )


if __name__ == "__main__":
    main()