"""Download ESA WorldCover (10 m) for the PySEBAL study area.

The PySEBAL extent of every scene in config.yaml is converted to lon/lat, the
3 x 3 degree WorldCover tiles covering it are located on the public AWS bucket,
and only the needed window is read, mosaicked and saved as one small GeoTIFF
(path: validation.wapor.landcover).

Usage:
    python scripts/download_worldcover.py [--year 2021] [--pad-deg 0.02] [--force]

Data: ESA WorldCover 10 m (CC BY 4.0). 2021 = v200, 2020 = v100.
Attribution: (c) ESA WorldCover project / Contains modified Copernicus Sentinel
data processed by ESA WorldCover consortium. DOI (2021): 10.5281/zenodo.7254221
"""
from __future__ import annotations

# --- Windows DLL guard (keep QGIS/OSGeo4W libraries out of this process) ---
import os

os.environ["PATH"] = os.pathsep.join(
    p for p in os.environ.get("PATH", "").split(os.pathsep)
    if "QGIS" not in p.upper() and "OSGEO" not in p.upper()
)
# ---------------------------------------------------------------------------

import argparse
import math
import sys
from contextlib import ExitStack
from pathlib import Path

import numpy as np
import rasterio
import yaml
from rasterio.merge import merge
from rasterio.warp import transform_bounds

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://esa-worldcover.s3.eu-central-1.amazonaws.com"
VERSIONS = {2020: "v100", 2021: "v200"}
CLASSES = {10: "Tree cover", 20: "Shrubland", 30: "Grassland", 40: "Cropland",
           50: "Built-up", 60: "Bare / sparse vegetation", 70: "Snow and ice",
           80: "Permanent water bodies", 90: "Herbaceous wetland",
           95: "Mangroves", 100: "Moss and lichen"}


def tile_name(lat0: int, lon0: int) -> str:
    ns = "N" if lat0 >= 0 else "S"
    ew = "E" if lon0 >= 0 else "W"
    return f"{ns}{abs(lat0):02d}{ew}{abs(lon0):03d}"


def tiles_for(xmin, ymin, xmax, ymax) -> list[tuple[int, int]]:
    """Lower-left corners (lat0, lon0) of the 3-degree tiles touching the bbox."""
    lat_start = int(3 * math.floor(ymin / 3))
    lon_start = int(3 * math.floor(xmin / 3))
    return [(lat, lon)
            for lat in range(lat_start, math.ceil(ymax), 3)
            for lon in range(lon_start, math.ceil(xmax), 3)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config" / "config.yaml"))
    ap.add_argument("--year", type=int, default=2021, choices=sorted(VERSIONS))
    ap.add_argument("--pad-deg", type=float, default=0.02)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)["validation"]["wapor"]
    if not cfg.get("landcover"):
        sys.exit("Set validation.wapor.landcover in config.yaml (output path).")
    out_path = ROOT / cfg["landcover"]
    if out_path.exists() and not args.force:
        sys.exit(f"Already exists (use --force to overwrite): {out_path}")

    # Union of all PySEBAL scene extents, in lon/lat
    boxes = []
    for sc in cfg["scenes"]:
        p = ROOT / sc["sebal_et"]
        if not p.exists():
            sys.exit(f"PySEBAL file not found: {p}")
        with rasterio.open(p) as s:
            boxes.append(transform_bounds(s.crs, "EPSG:4326", *s.bounds))
    pad = args.pad_deg
    xmin = min(b[0] for b in boxes) - pad
    ymin = min(b[1] for b in boxes) - pad
    xmax = max(b[2] for b in boxes) + pad
    ymax = max(b[3] for b in boxes) + pad
    print(f"Study area (lon/lat): {xmin:.4f}, {ymin:.4f}, {xmax:.4f}, {ymax:.4f}")

    ver = VERSIONS[args.year]
    urls = []
    for lat0, lon0 in tiles_for(xmin, ymin, xmax, ymax):
        t = tile_name(lat0, lon0)
        urls.append(f"{BASE}/{ver}/{args.year}/map/"
                    f"ESA_WorldCover_10m_{args.year}_{ver}_{t}_Map.tif")
    print(f"WorldCover {args.year} ({ver}): {len(urls)} tile(s)")
    for u in urls:
        print(f"  {u}")

    env = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
               CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
               GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_RETRY_DELAY="2")
    with rasterio.Env(**env), ExitStack() as stack:
        dsets = []
        for u in urls:
            try:
                dsets.append(stack.enter_context(rasterio.open(u)))
            except rasterio.errors.RasterioIOError as exc:
                sys.exit(f"Could not open tile:\n  {u}\n  {exc}\n"
                         "Check your internet connection or download the tile "
                         "manually from https://esa-worldcover.org/")
        mosaic, transform = merge(dsets, bounds=(xmin, ymin, xmax, ymax), nodata=0)

    profile = dict(driver="GTiff", height=mosaic.shape[1], width=mosaic.shape[2],
                   count=1, dtype=mosaic.dtype, crs="EPSG:4326",
                   transform=transform, nodata=0, compress="lzw",
                   tiled=True, blockxsize=256, blockysize=256)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out_path, "w", **profile) as dst:
        dst.write(mosaic[0], 1)
        dst.update_tags(SOURCE="ESA WorldCover 10 m", YEAR=str(args.year),
                        VERSION=ver, LICENSE="CC BY 4.0")

    valid = mosaic[0][mosaic[0] != 0]
    print(f"\nSaved {out_path}  ({mosaic.shape[2]} x {mosaic.shape[1]} px)")
    print("Class shares in the study area:")
    vals, counts = np.unique(valid, return_counts=True)
    for v, c in sorted(zip(vals, counts), key=lambda t: -t[1]):
        print(f"  {int(v):>3}  {CLASSES.get(int(v), 'unknown'):<26}{100 * c / valid.size:6.1f} %")


if __name__ == "__main__":
    main()