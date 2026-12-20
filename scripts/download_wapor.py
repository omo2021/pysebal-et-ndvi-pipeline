"""Download WaPOR v3 AETI rasters for the PySEBAL scene dates using wapordl.

For each scene in config.yaml (validation.wapor.scenes) the bounding box of the
PySEBAL raster is used as region, the dekad (or month) containing the scene
date is downloaded, and the file is copied to the path given in 'wapor:'.

Usage:
    python scripts/download_wapor.py [--product L1-AETI-D] [--pad-deg 0.05] [--force]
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
import calendar
import shutil
import sys
from datetime import date
from pathlib import Path

import rasterio
import yaml
from rasterio.warp import transform_bounds
from wapordl import wapor_map

ROOT = Path(__file__).resolve().parents[1]


def period_for(product: str, d: date) -> list[str]:
    """Start/end dates of the dekad or month that contains d."""
    last = calendar.monthrange(d.year, d.month)[1]
    kind = product.rsplit("-", 1)[1]
    if kind == "D":
        start, end = ((1, 10) if d.day <= 10 else (11, 20) if d.day <= 20 else (21, last))
    elif kind == "M":
        start, end = 1, last
    else:
        raise SystemExit(f"Unsupported product '{product}' (use ...-D or ...-M).")
    return [date(d.year, d.month, start).isoformat(), date(d.year, d.month, end).isoformat()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config" / "config.yaml"))
    ap.add_argument("--product", default="L1-AETI-D")
    ap.add_argument("--pad-deg", type=float, default=0.05)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--key", default="wapor",
                    help="config key with the output path: wapor (AETI) or wapor_ret (RET)")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        scenes = yaml.safe_load(f)["validation"]["wapor"]["scenes"]

    failures = 0
    for sc in scenes:
        d = date.fromisoformat(sc["date"])
        out_path = ROOT / sc[args.key]
        print(f"\n[{sc['label']}]")
        if out_path.exists() and not args.force:
            print(f"  already exists, skipped (use --force): {out_path}")
            continue

        sebal = ROOT / sc["sebal_et"]
        if not sebal.exists():
            sys.exit(f"PySEBAL file not found: {sebal}")
        with rasterio.open(sebal) as s:
            xmin, ymin, xmax, ymax = transform_bounds(s.crs, "EPSG:4326", *s.bounds)
        pad = args.pad_deg
        region = [xmin - pad, ymin - pad, xmax + pad, ymax + pad]
        period = period_for(args.product, d)
        print(f"  region (lon/lat): {[round(v, 4) for v in region]}")
        print(f"  period          : {period}")

        tmp = out_path.parent / f"_wapordl_{args.product}_{sc['date']}"
        tmp.mkdir(parents=True, exist_ok=True)

        fps = wapor_map(region, args.product, period, str(tmp),
                        separate_unscale=True, unit_conversion="none")
        fps = [fps] if isinstance(fps, (str, Path)) else list(fps)
        if len(fps) != 1:
            failures += 1
            print(f"  expected exactly 1 file, got {len(fps)}: {fps}")
            continue

        out_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fps[0], out_path)
        with rasterio.open(out_path) as r:
            a = r.read(1, masked=True).astype("float64")
            sc_, off_ = (r.scales[0], r.offsets[0]) if r.scales else (1.0, 0.0)
            print(f"  saved           : {out_path}")
            print(f"  size / CRS      : {r.width}x{r.height}  {r.crs}")
            print(f"  nodata          : {r.nodata}")
            print(f"  metadata scale  : {sc_}  offset: {off_}")
            print(f"  stored range    : {a.min():.3f} .. {a.max():.3f}  (mean {a.mean():.3f})")
            print(f"  after scaling   : {a.min()*sc_+off_:.3f} .. {a.max()*sc_+off_:.3f}")
        shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        sys.exit(f"\n{failures} scene(s) failed - see messages above.")
    print("\nDone. Check the value ranges above, then run: python src/06_validate_wapor.py")


if __name__ == "__main__":
    main()